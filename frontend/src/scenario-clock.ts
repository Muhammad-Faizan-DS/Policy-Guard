export type EventKey = 'breakdown' | 'notification' | 'arrival'
export type Incident = Record<EventKey, string>
export type Clock = { start:'breakdown'|'notification'|null; end:'arrival'|null; minutes:number|null; issue:string|null }
export const events: Record<EventKey,string> = {
  breakdown:'Breakdown occurred', notification:'Provider was notified', arrival:'Replacement bus arrived',
}

// All form fields represent UTC civil minutes. Round-trip validation rejects impossible dates.
function instant(value:string):number|null {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(value)) return null
  const time = Date.parse(value + ':00Z')
  return Number.isFinite(time) && new Date(time).toISOString().slice(0,16) === value ? time : null
}

export function runClock(clock:Clock, input:Incident) {
  const start = clock.start ? instant(input[clock.start]) : null
  const arrival = instant(input.arrival)
  const due = start !== null && clock.minutes !== null ? start + clock.minutes * 60000 : null
  const unavailable = {start, due, arrival, elapsed:null, margin:null, status:'Cannot determine' as const}
  const breakdown = instant(input.breakdown)
  if (clock.start === 'notification' && start !== null && breakdown !== null && start < breakdown)
    return {...unavailable, reason:'Provider notification precedes the breakdown. Check the entered dates.'}
  if (arrival !== null && start !== null && arrival < start)
    return {...unavailable, reason:'Arrival precedes the start of this clock. Check the entered dates.'}
  const elapsed = start !== null && arrival !== null && clock.end === 'arrival' ? (arrival - start) / 60000 : null
  if (clock.issue || !clock.start || due === null || arrival === null || elapsed === null) {
    const reason = clock.issue || (start === null && clock.start ? 'Enter a valid date and time for “' + events[clock.start] + '”.'
      : arrival === null ? 'Enter a valid replacement bus arrival date and time.' : 'The source does not establish a complete rule.')
    return {...unavailable, elapsed, reason}
  }
  const margin = (due - arrival) / 60000
  return {start, due, arrival, elapsed, margin,
    status:margin >= 0 ? 'Met' as const : 'Missed' as const,
    reason:'This clock starts when ' + (clock.start === 'breakdown' ? 'the breakdown occurs' : 'the provider is notified') + ' and stops when the replacement bus arrives.'}
}
