import {useState} from 'react'
import './presentation-logins.css'

const organizations = [
  {name:'Demo Cedar School', email:'demo-school@example.test'},
  {name:'Demo Blue Bus', email:'demo-transport@example.test'},
]
export type DemoLogin = {name:string; email:string; password:string}
export const localPresentation = ['localhost','127.0.0.1','[::1]'].includes(window.location.hostname)

function selectLogins(users:unknown):DemoLogin[] {
  if (!localPresentation || !users || typeof users !== 'object') return []
  return organizations.flatMap(org=>{
    const password=(users as Record<string,unknown>)[org.email]
    return typeof password==='string' && password.length>0 ? [{...org,password}] : []
  })
}

export function initialPresentationLogins():DemoLogin[] {
  const host=window as Window & {policyGuardPresentationUsers?:unknown}
  return selectLogins(host.policyGuardPresentationUsers)
}

export default function PresentationLogins({logins,onLoad,onUse}:{
  logins:DemoLogin[]; onLoad:(value:DemoLogin[])=>void; onUse:(value:DemoLogin)=>void
}) {
  const [message,setMessage]=useState('')
  if(!logins.length && !localPresentation) return null

  async function openFile(file:File) {
    try {
      if(file.size>65536) throw Error()
      const accounts=selectLogins(JSON.parse(await file.text()).users)
      if(accounts.length!==organizations.length) throw Error()
      onLoad(accounts)
      setMessage('')
    } catch {setMessage('Choose the demo account file for Cedar School and Blue Bus.')}
  }
  async function copy(value:string,field:string,org:string) {
    try {await navigator.clipboard.writeText(value);setMessage(org+' '+field+' copied.')}
    catch {setMessage('Select the displayed '+field+' and copy it manually.')}
  }
  if(!logins.length) return <details className="presentation-picker"><summary>Show demo logins</summary>
    <label className="field">Local demo account file<input type="file" accept=".json,application/json"
      onChange={event=>{const file=event.currentTarget.files?.[0];event.currentTarget.value='';if(file)void openFile(file)}}/></label>
    <small>Select demo-accounts.json or development.json from this workspace.</small>
    {message && <p role="status">{message}</p>}</details>
  return <section className="presentation-logins" aria-label="Demo logins"><h3>Demo logins</h3>
    {logins.map(account=><article key={account.email} aria-label={account.name}>
      <div className="presentation-title"><h4>{account.name}</h4>
        <button type="button" className="text-button" onClick={()=>{onUse(account);setMessage(account.name+' selected.')}}>Fill form</button></div>
      {([['Email',account.email],['Password',account.password]] as const).map(([field,value])=>
        <div className="presentation-row" key={field}><div><small>{field}</small><code>{value}</code></div>
          <button type="button" className="text-button" aria-label={'Copy '+account.name+' '+field.toLowerCase()}
            onClick={()=>void copy(value,field.toLowerCase(),account.name)}>Copy</button></div>)}
    </article>)}
    <div role="status" className="presentation-feedback">{message}</div>
  </section>
}
