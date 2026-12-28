import React, {useEffect, useImperativeHandle, useLayoutEffect, useRef, useState} from 'react'
import {ask, describeError, vote} from './api'
import Icon from './Icon'
import {prompts} from './content'

// Check the intended floating position, even while the launcher is parked
// in the footer. This keeps layout stable when scrolling past controls.
function Launcher({open, activate}) {
  const slot = useRef()
  const button = useRef()
  useLayoutEffect(() => {
    const controls = document.querySelectorAll('header a, header button, main button, summary, footer a')
    function place() {
      const target = slot.current.getBoundingClientRect()
      const blocked = Array.from(controls).some(control => {
        const r = control.getBoundingClientRect()
        return r.right > target.left - 6 && r.left < target.right + 6 &&
          r.bottom > target.top - 6 && r.top < target.bottom + 6
      })
      button.current.classList.toggle('docked', blocked)
    }
    place()
    const observer = new ResizeObserver(place)
    observer.observe(document.body)
    controls.forEach(control => observer.observe(control))
    window.addEventListener('scroll', place, {passive:true})
    window.addEventListener('resize', place)
    return () => {
      observer.disconnect()
      window.removeEventListener('scroll', place)
      window.removeEventListener('resize', place)
    }
  }, [])
  return <>
    <span ref={slot} className="launcher-slot" aria-hidden="true"/>
    <button ref={button} className="launcher" hidden={open} aria-label="Open CloudAssist support"
      aria-haspopup="dialog" onClick={activate}><Icon name="cloud" size={29}/></button>
  </>
}

function Waiting() {
  const [visible, show] = useState(false)
  useEffect(() => {
    const timer = setTimeout(() => show(true), 250)
    return () => clearTimeout(timer)
  }, [])
  return <span className={'waiting' + (visible ? ' visible' : ' sr')}>Waiting for an answer</span>
}

function Feedback({receipt}) {
  const [state, set] = useState({})
  const active = useRef()
  useEffect(() => () => active.current?.abort(), [])
  async function submit(rating) {
    if (active.current) return
    const request = new AbortController()
    active.current = request
    set({pending: true, rating})
    try {
      await vote(receipt, rating, request.signal)
      if (!request.signal.aborted) set({done: true, rating})
    } catch (error) {
      if (!request.signal.aborted) set({error, rating})
    } finally {
      active.current = null
    }
  }
  return <div className="feedback" role="group" aria-label="Rate this reply">
    {!receipt ? 'Feedback unavailable' : state.done ?
      <span role="status"><Icon name="check" size={16}/>Thanks for your feedback</span> :
      state.error ? <div role="status" className="notice">
        {state.error.status === 409 ? describeError(409) : 'Couldn’t confirm feedback.'}
        {state.error.retry && <button onClick={() => submit(state.rating)}>Retry feedback</button>}
      </div> : <>
        <span>{state.pending ? 'Sending feedback…' : 'Was this helpful?'}</span>
        {['up', 'down'].map(rating => <button key={rating} disabled={state.pending}
          aria-label={rating === 'up' ? 'Helpful' : 'Not helpful'} onClick={() => submit(rating)}>
          <Icon name={rating} size={17}/></button>)}
      </>}
  </div>
}

function Stamp({date}) {
  return <time dateTime={date.toISOString()}>{date.toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'})}</time>
}

function Turn({item, retry, busy, latest, send}) {
  return <div className="turn">
    <div className="visitor"><span className="sr">You said </span>{item.question}</div>
    <Stamp date={item.start}/>
    {item.error ? <div className="notice">{describeError(item.error.status)}
      {item.error.retry && <button disabled={busy} onClick={retry}>Retry</button>}
    </div> : !item.result ? <Waiting/> : <>
      <div className="bubble" data-kind={item.result.kind}>
        <span className="sr">CloudAssist AI said </span>{item.result.reply}
      </div>
      <Stamp date={item.end}/>
      <Feedback receipt={item.result.responseId}/>
      {latest && item.result.kind !== 'answer' && <button className="suggest"
        onClick={() => send('What payment methods do you accept?')}>What payment methods do you accept?</button>}
    </>}
  </div>
}

export default function Chat({ref}) {
  const panel = useRef()
  const input = useRef()
  const log = useRef()
  const opener = useRef()
  const stick = useRef(true)
  const pending = useRef()
  const sequence = useRef(0)
  const [open, setOpen] = useState(false)
  const [draft, setDraft] = useState('')
  const [confirm, setConfirm] = useState(false)
  const [items, setItems] = useState([])
  const busy = items.some(item => !item.result && !item.error)

  function focus() {
    input.current?.focus({preventScroll: true})
  }
  function clear() {
    pending.current?.abort()
    pending.current = null
    setItems([])
    setDraft('')
    setConfirm(false)
    stick.current = true
  }
  async function send(text, retry) {
    const question = text.trim()
    if (!question || pending.current || confirm) return
    const request = new AbortController()
    pending.current = request
    const turn = {id: ++sequence.current, question, start: new Date()}
    setItems(list => [...list.filter(entry => entry !== retry), turn])
    stick.current = true
    focus()
    let outcome
    try {
      outcome = {result: await ask(question, request.signal), end: new Date()}
    } catch (error) {
      outcome = {error}
    }
    // A reset can be followed immediately by a different request.
    if (pending.current !== request) return
    pending.current = null
    setItems(list => list.map(entry => entry === turn ? {...turn, ...outcome} : entry))
  }
  function submit() {
    if (!draft.trim() || pending.current || confirm) return
    send(draft)
    setDraft('')
  }
  useImperativeHandle(ref, () => ({
    open(control, question) {
      opener.current = control
      setOpen(true)
      if (question) send(question)
      else focus()
    }
  }))

  useLayoutEffect(() => {
    const el = panel.current
    if (!open) {
      if (el.open) {
        el.close()
        opener.current?.focus({preventScroll: true})
      }
      return
    }
    const mobile = matchMedia('(max-width: 640px)')
    function display() {
      if (el.open) el.close()
      el.setAttribute('aria-modal', String(mobile.matches))
      if (mobile.matches) el.showModal()
      else el.show()
      if (el.querySelector('.confirmation')) el.querySelector('.confirmation button').focus()
      else focus()
    }
    // Some mobile browsers shrink just the visual viewport for the keyboard.
    const viewport = window.visualViewport
    function fitKeyboard() {
      const resize = viewport && viewport.scale === 1 && innerHeight - viewport.height > 80
      el.style.setProperty('--available', resize ? viewport.height + 'px' : '')
      el.style.setProperty('--keyboard', resize ? Math.max(0, innerHeight - viewport.height - viewport.offsetTop) + 'px' : '')
    }
    // Native showModal makes the background inert. Edge can still tab into
    // browser chrome, so wrap at both ends using the currently enabled controls.
    function cycle(event) {
      if (event.key !== 'Tab' || !el.matches(':modal') ||
          event.ctrlKey || event.altKey || event.metaKey) return
      const stops = [...el.querySelectorAll('button:enabled, textarea:enabled')]
        .filter(node => !node.closest('[inert]') && node.getClientRects().length)
      const first = stops[0]
      const last = stops.at(-1)
      const current = document.activeElement
      if (!el.contains(current) || current === el || current === (event.shiftKey ? first : last)) {
        event.preventDefault()
        const next = event.shiftKey ? last : first
        next?.focus()
      }
    }
    document.addEventListener('keydown', cycle)
    display()
    fitKeyboard()
    mobile.addEventListener('change', display)
    viewport?.addEventListener('resize', fitKeyboard)
    viewport?.addEventListener('scroll', fitKeyboard)
    return () => {
      document.removeEventListener('keydown', cycle)
      mobile.removeEventListener('change', display)
      viewport?.removeEventListener('resize', fitKeyboard)
      viewport?.removeEventListener('scroll', fitKeyboard)
    }
  }, [open])

  useLayoutEffect(() => {
    if (!open) return
    if (confirm) panel.current.querySelector('.confirmation button').focus()
    else focus()
  }, [confirm, open])
  useLayoutEffect(() => {
    const area = log.current
    const scroll = () => {
      if (stick.current) area.scrollTop = area.scrollHeight
    }
    scroll()
    const observer = new ResizeObserver(scroll)
    observer.observe(area)
    observer.observe(area.firstElementChild)
    return () => observer.disconnect()
  }, [open, items])

  function minimize() {
    setConfirm(false)
    setOpen(false)
  }
  function escape(e) {
    e.preventDefault()
    if (confirm) setConfirm(false)
    else minimize()
  }

  return <>
    <Launcher open={open} activate={e => ref.current.open(e.currentTarget)}/>
    <dialog ref={panel} aria-labelledby="chat-name" onCancel={escape}
      onKeyDown={e => {if (e.key === 'Escape' && !e.nativeEvent.isComposing) escape(e)}}>
      <div className="bar">
        <span className="badge"><Icon name="cloud" size={26}/></span>
        <div><h2 id="chat-name">CloudAssist AI</h2><span>Automated support</span></div>
        <button aria-label="Reset conversation" disabled={confirm || (!items.length && !draft)}
          onClick={() => setConfirm(true)}><Icon name="reset"/></button>
        <button aria-label="Minimize chat" onClick={minimize}><Icon name="minus"/></button>
      </div>
      {confirm && <div className="confirmation" role="group" aria-label="Clear chat and draft?">
        <strong>Clear chat and draft?</strong>
        <button onClick={() => setConfirm(false)}>Cancel</button>
        <button onClick={clear}>Clear</button>
      </div>}
      <div className="transcript" ref={log} inert={confirm} onScroll={e => {
        const el = e.currentTarget
        if (el.clientHeight) stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 56
      }}>
        <div>
          <div className="bubble welcome"><strong>Hi, welcome to Foldwell!</strong>
            I can help with shipping, returns and payments. I can’t access individual orders.</div>
          {!items.length && <div className="suggestions">
            {prompts.map(([, question]) => <button className="suggest" key={question}
              onClick={() => send(question)}>{question}<Icon name="diagonal" size={15}/></button>)}
          </div>}
          <div role="log" aria-label="Conversation" aria-live="polite" aria-relevant="additions">
            {items.map((item, index) => <Turn key={item.id}
              item={item} latest={index === items.length - 1} busy={busy}
              retry={() => send(item.question, item)} send={send}/>)}
          </div>
        </div>
      </div>
      <div className="composer" inert={confirm}>
        <div className="entry">
          <textarea ref={input} aria-label="Message CloudAssist" aria-describedby="privacy" rows="1"
            placeholder="Ask a question…" value={draft} maxLength={500} autoComplete="off" spellCheck={false}
            onChange={e => setDraft(e.target.value)} onKeyDown={e => {
              if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing && e.keyCode !== 229) {
                e.preventDefault()
                if (!e.repeat) submit()
              }
            }}/>
          <button aria-label="Send question" disabled={busy || !draft.trim()} onClick={submit}>
            <Icon name="send" size={21}/></button>
        </div>
        <div id="privacy">Leave out personal details. <span>{draft.length}/500</span></div>
      </div>
    </dialog>
  </>
}
