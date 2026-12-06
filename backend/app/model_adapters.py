"""Bounded provider transports. No provider error bodies, headers or reasoning persisted."""
import asyncio
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
import json
import re
import time
import httpx

GROQ_MODELS=frozenset({'openai/gpt-oss-120b','openai/gpt-oss-20b'})
LOCAL_MODELS=frozenset({'qwen2.5:3b','gemma3:4b','llama3.2:1b','llama3.1:8b','phi3:mini','granite3.3:2b'})


class ProviderError(Exception):
    def __init__(self,code,retry_after=0,actual_model=None):
        self.code,self.retry_after=code,retry_after
        self.actual_model=actual_model
        super().__init__(code)


def retry_delay(value,now=None):
    now=time.time() if now is None else now
    try:
        delay=float(value)
    except (ValueError,TypeError):
        try:
            delay=parsedate_to_datetime(value).timestamp()-now
        except (ValueError,TypeError,OverflowError):
            delay=60
    return max(1,min(delay,86400))


def reset_seconds(value):
    parts=re.findall(r'(\d+(?:\.\d+)?)(ms|s|m|h|d)',value or '')
    return min(86400,sum(float(n)*{'ms':.001,'s':1,'m':60,'h':3600,'d':86400}[unit] for n,unit in parts))


@dataclass(frozen=True)
class Target:
    provider:str
    model:str
    context_tokens:int
    output_tokens:int
    keep_alive:str|int=0


@dataclass
class Generation:
    model:str
    content:str
    timing:dict
    usage:dict


async def bounded_lines(response):
    pending=bytearray();size=0
    async for block in response.aiter_bytes():
        size+=len(block)
        if size>262144:
            raise ProviderError('provider_response_too_large')
        pending.extend(block)
        while b'\n' in pending:
            line,_,rest=pending.partition(b'\n');pending=bytearray(rest)
            yield line.decode('utf-8')
    if pending:
        yield pending.decode('utf-8')


def strict_schema(schema):
    # Provider grammar constrains shape/enums; local Pydantic validates all bounds.
    if isinstance(schema,list):
        return [strict_schema(x) for x in schema]
    if isinstance(schema,dict):
        return {k:strict_schema(v) for k,v in schema.items() if k not in {'title','maxLength','minLength','maxItems','minItems'}}
    return schema


class Adapters:
    def __init__(self,settings,transport=None):
        self.settings,self.transport=settings,transport

    async def catalog(self,provider):
        if provider=='groq' and (self.settings.offline or not self.settings.cloud_enabled or not self.settings.free_confirmed or not self.settings.groq_key.get_secret_value()):
            raise ProviderError('cloud_operator_permission_required')
        url=self.settings.ollama_url+'/api/tags' if provider=='ollama' else 'https://api.groq.com/openai/v1/models'
        headers={} if provider=='ollama' else {'Authorization':'Bearer '+self.settings.groq_key.get_secret_value()}
        try:
            async with httpx.AsyncClient(timeout=5,trust_env=False,follow_redirects=False,transport=self.transport) as client:
                response=await client.get(url,headers=headers)
            self.check_status(response)
            body=response.json()
            return {x['name'] for x in body['models']} if provider=='ollama' else {x['id'] for x in body['data'] if x.get('active',True)}
        except ProviderError:
            raise
        except (httpx.HTTPError,ValueError,KeyError,TypeError):
            raise ProviderError('provider_unavailable',30) from None

    @staticmethod
    def check_status(response):
        if response.status_code==429:
            raise ProviderError('quota_limited',retry_delay(response.headers.get('retry-after')))
        if response.status_code in {401,403}:
            raise ProviderError('provider_credentials_rejected')
        if response.status_code in {408,500,502,503,504}:
            raise ProviderError('provider_unavailable',30)
        if response.status_code>=400:
            raise ProviderError('provider_request_rejected')

    async def generate(self,target,messages,schema,on_progress=None,*,cloud_authorized=False):
        if target.provider=='groq' and (not cloud_authorized or self.settings.offline or not self.settings.cloud_enabled or not self.settings.free_confirmed or not self.settings.groq_key.get_secret_value()):
            raise ProviderError('cloud_operator_permission_required')
        if target.provider=='groq' and target.model not in GROQ_MODELS or target.provider=='ollama' and target.model not in LOCAL_MODELS:
            raise ProviderError('model_not_allowlisted')
        if target.provider not in {'groq','ollama'}:
            raise ProviderError('provider_not_allowlisted')
        if not 1<=target.output_tokens<=1024 or not 512<=target.context_tokens<=8192:
            raise ProviderError('invalid_model_budget')
        started=time.perf_counter()
        timeout=120
        if target.provider=='ollama':
            url=self.settings.ollama_url+'/api/chat'
            payload={'model':target.model,'messages':messages,'format':schema,'stream':True,'keep_alive':target.keep_alive,
                'options':{'temperature':0,'num_ctx':target.context_tokens,'num_predict':target.output_tokens,'num_thread':4}}
            headers={}
        else:
            # Groq strict JSON-schema mode does not support streaming. Never
            # request reasoning content; only the final JSON is read or saved.
            url='https://api.groq.com/openai/v1/chat/completions'
            payload={'model':target.model,'messages':messages,'temperature':0,'stream':False,
                'max_completion_tokens':target.output_tokens,'reasoning_effort':'low',
                'response_format':{'type':'json_schema','json_schema':{'name':'policyguard','strict':True,'schema':strict_schema(schema)}}}
            headers={'Authorization':'Bearer '+self.settings.groq_key.get_secret_value()}
        try:
            async with asyncio.timeout(timeout):
                async with httpx.AsyncClient(timeout=timeout,trust_env=False,follow_redirects=False,transport=self.transport) as client:
                    if target.provider=='ollama':
                        capability=await client.post(self.settings.ollama_url+'/api/show',json={'model':target.model})
                        self.check_status(capability)
                        if 'completion' not in capability.json().get('capabilities',[]):
                            raise ProviderError('model_completion_capability_missing')
                    async with client.stream('POST',url,json=payload,headers=headers) as response:
                        self.check_status(response)
                        size=0
                        if target.provider=='ollama':
                            content='';final=None;first=None
                            async for line in bounded_lines(response):
                                size+=len(line.encode())
                                if size>262144:
                                    raise ProviderError('provider_response_too_large')
                                if not line:
                                    continue
                                item=json.loads(line)
                                if item.get('error'):
                                    raise ProviderError('local_generation_failed')
                                if item.get('model')!=target.model:
                                    raise ProviderError('actual_model_mismatch',actual_model=str(item.get('model',''))[:100])
                                piece=item.get('message',{}).get('content','')
                                content+=piece
                                if piece and first is None:
                                    first=time.perf_counter()-started
                                if on_progress and piece:
                                    on_progress(len(content))
                                if item.get('done'):
                                    final=item
                            if not final or final.get('done_reason')=='length':
                                raise ProviderError('incomplete_model_output')
                            timing={'seconds':time.perf_counter()-started,'first_token_seconds':first}
                            for name in ('load_duration','prompt_eval_duration','eval_duration','total_duration'):
                                if isinstance(final.get(name),int):
                                    timing[name+'_seconds']=final[name]/1_000_000_000
                            return Generation(target.model,content,timing,
                                {'input_tokens':final.get('prompt_eval_count'),'output_tokens':final.get('eval_count')})
                        body=bytearray()
                        async for block in response.aiter_bytes():
                            size+=len(block)
                            if size>262144:
                                raise ProviderError('provider_response_too_large')
                            body.extend(block)
                        data=json.loads(body)
                        if data.get('model')!=target.model:
                            raise ProviderError('actual_model_mismatch',actual_model=str(data.get('model',''))[:100])
                        choice=data['choices'][0]
                        if choice.get('finish_reason')!='stop':
                            raise ProviderError('incomplete_model_output')
                        usage=data.get('usage',{})
                        return Generation(target.model,choice['message']['content'],{'seconds':time.perf_counter()-started},
                            {'input_tokens':usage.get('prompt_tokens'),'output_tokens':usage.get('completion_tokens'),
                             'rate_limits':{name:response.headers[name][:80] for name in ('x-ratelimit-remaining-requests','x-ratelimit-remaining-tokens','x-ratelimit-reset-requests','x-ratelimit-reset-tokens') if name in response.headers}})
        except ProviderError:
            raise
        except (TimeoutError,httpx.TimeoutException):
            raise ProviderError('provider_timeout',30) from None
        except httpx.HTTPError:
            raise ProviderError('provider_disconnected',30) from None
        except (ValueError,KeyError,TypeError,IndexError):
            raise ProviderError('invalid_provider_response') from None
