import {test,expect} from '@playwright/test'
import {runClock, type Clock, type Incident} from '../src/scenario-clock'

const policy:Clock={start:'breakdown',end:'arrival',minutes:30,issue:null}
const contract:Clock={...policy,start:'notification'}
const input:Incident={breakdown:'2026-11-29T08:00',notification:'2026-11-29T08:10',arrival:'2026-11-29T08:35'}

test('equal limits with different triggers and inclusive deadlines',()=>{
  expect(runClock(policy,input)).toMatchObject({status:'Missed',elapsed:35,margin:-5})
  expect(runClock(contract,input)).toMatchObject({status:'Met',elapsed:25,margin:5})
  const exact={...input,arrival:'2026-11-29T08:30'}
  expect(runClock(policy,exact)).toMatchObject({status:'Met',margin:0})
  expect(runClock(contract,exact)).toMatchObject({status:'Met',margin:10})
})
test('each clock checks its own timestamps and constraints',()=>{
  const missing={...input,notification:''}
  expect(runClock(policy,missing).status).toBe('Missed')
  expect(runClock(contract,missing)).toMatchObject({status:'Cannot determine',due:null})
  expect(runClock(contract,{...input,arrival:input.breakdown}).status).toBe('Cannot determine')
  expect(runClock(contract,{...input,notification:'2026-11-29T07:59'}).status).toBe('Cannot determine')
  expect(runClock(policy,{...input,arrival:''}).due).toBe(Date.parse('2026-11-29T08:30Z'))
  expect(runClock(policy,{...input,breakdown:'2026-02-30T08:00'}).status).toBe('Cannot determine')
})
test('explicit dates distinguish a midnight crossing from a negative interval',()=>{
  const overnight={breakdown:'2026-11-29T23:55',notification:'2026-11-30T00:05',arrival:'2026-11-30T00:28'}
  expect(runClock(policy,overnight)).toMatchObject({status:'Missed',elapsed:33,margin:-3})
  expect(runClock(contract,overnight)).toMatchObject({status:'Met',elapsed:23,margin:7})
  expect(runClock(policy,{...overnight,arrival:'2026-11-29T00:28'}).status).toBe('Cannot determine')
})
test('a known elapsed time can be shown even when promptly gives no maximum',()=>{
  expect(runClock({...contract,minutes:null,issue:'No numeric deadline.'},input))
    .toMatchObject({status:'Cannot determine',elapsed:25,due:null,margin:null})
})

