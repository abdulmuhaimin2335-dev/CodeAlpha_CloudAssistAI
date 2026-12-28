import React, {useRef} from 'react'
import {createRoot} from 'react-dom/client'
import Icon from './Icon'
import Chat from './Chat'
import {faqs, prompts, topics} from './content'
import './site.css'
import './chat.css'

function Logo() {
  return <a className="logo" href="#top" aria-label="Foldwell home">
    <img src="/fold.svg" alt="" width="36" height="36"/>foldwell
  </a>
}

function HeroArt() {
  return <div className="art" aria-hidden="true">
    <svg viewBox="0 0 560 500" fill="none">
      <circle cx="283" cy="255" r="204" fill="#ddebce"/>
      <g stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
        <path strokeDasharray="6 9" d="M36 386C107 347 40 282 23 319S77 380 137 308M432 323c111 1 125-94 87-88s0 84 37 55"/>
        <path d="M35 367l-1 22 22-5M90 153l-25-13m38-5-13-22m36 12-1-24" strokeWidth="4"/>
        <path fill="var(--leaf)" d="M446 58q1 32 30 35-29 2-30 35-2-32-30-35 28-3 30-35Z"/>
        <path fill="currentColor" d="M486 126q0 16 15 18-15 1-15 18-1-17-15-18 14-2 15-18Z"/>
        <path fill="var(--paper)" d="M116 385q1 19 18 21-17 2-18 21-1-19-18-21 17-2 18-21Z"/>
      </g>
    </svg>
    <img src="/tote.svg" fetchPriority="high" width="560" height="500" alt=""/>
  </div>
}

function PolicyList({id, title, items}) {
  return <section className="wrap rule" id={id} aria-labelledby={id + '-title'}>
    <h2 id={id + '-title'}>{title}</h2>
    <div>{items.map(([label, copy, icon]) =>
      <details key={label}>
        <summary>{icon && <Icon name={icon} size={24}/>}<span>{label}</span><Icon name="plus"/></summary>
        <p>{copy}</p>
      </details>)}</div>
  </section>
}

function Collection() {
  return <section className="collection" id="collection" aria-labelledby="bags">
    <div className="wrap">
      <div className="intro">
        <h2 id="bags">The collection</h2>
        <p>Foldwell is a fictional Indian bag brand. Our three everyday shapes are made for market mornings, quick errands and the daily commute.</p>
      </div>
      <div className="grid">
        {['Canvas tote', 'Crossbody sling', 'City daypack'].map((name, i) =>
          <figure key={name}>
            <img width="560" height="500" loading="lazy" src={'/' + ['tote', 'sling', 'pack'][i] + '.svg'}
              alt={['Cream tote with pine straps and a leaf green tag', 'Half-moon sling in terracotta', 'Blue daypack with a front zip pocket'][i]}/>
            <figcaption>{name}</figcaption>
          </figure>)}
      </div>
    </div>
  </section>
}

function App() {
  const chat = useRef()
  const open = event => chat.current.open(event.currentTarget)
  return <>
    <a className="skip" href="#main">Skip to main content</a>
    <header id="top"><div className="wrap mast">
      <Logo/>
      <nav aria-label="Main">
        <a href="#topics">Help topics</a>
        <a href="#collection">Collection</a>
        <a href="#faq">FAQs</a>
      </nav>
      <button className="outline" onClick={open}><Icon name="cloud"/>Chat with us</button>
    </div></header>
    <main id="main">
      <section className="hero wrap" aria-labelledby="headline">
        <div className="copy">
          <div className="eyebrow"><span aria-hidden="true"/>Foldwell help centre</div>
          <h1 id="headline">How can<br/>we <span>help?
            <svg aria-hidden="true" viewBox="0 0 234 22"><path fill="currentColor" d="M2 15Q99-9 231 9Q239 12 227 16Q117 8 6 22Q-2 21 2 15"/></svg>
          </span></h1>
          <p>From tracking your order to returning a bag, get answers to your Foldwell questions.</p>
          <button className="primary" onClick={open}><Icon name="cloud" size={24}/>Ask CloudAssist<Icon name="arrow"/></button>
          <small>Fictional store demo · No live order access</small>
        </div>
        <HeroArt/>
      </section>
      <section className="quick" aria-labelledby="popular"><div className="wrap">
        <h2 id="popular">Popular questions</h2>
        {prompts.map(([icon, question]) =>
          <button key={question} onClick={e => chat.current.open(e.currentTarget, question)}>
            <Icon name={icon} size={22}/>{question}<Icon name="diagonal" size={17}/>
          </button>)}
      </div></section>
      <PolicyList id="topics" title="Help topics" items={topics}/>
      <Collection/>
      <PolicyList id="faq" title="Frequently asked questions" items={faqs}/>
    </main>
    <footer><div className="wrap">
      <Logo/>
      <p>Foldwell is a fictional store for the CloudAssist AI demo. No purchases or order changes are possible. Chat stays in this tab until cleared or reloaded. Leave personal details out.</p>
      <a href="#top">Back to top <Icon name="send" size={16}/></a>
    </div></footer>
    <Chat ref={chat}/>
  </>
}

createRoot(document.getElementById('root')).render(<App/>)
