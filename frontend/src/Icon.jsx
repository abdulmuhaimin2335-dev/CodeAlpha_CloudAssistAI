import React from 'react'

const icons = {
  cloud: 'M6 17.5H6a5 5 0 0 1-.4-10 6.6 6.6 0 0 1 12.6 1A4.55 4.55 0 0 1 18 17.6h-6.8L6 21.1zm2.5-5.4h7',
  arrow: 'M4 12h16m-6-6 6 6-6 6',
  diagonal: 'M5 19 19 5M6 5h13v13',
  send: 'M12 20V4m-7 7 7-7 7 7',
  minus: 'M5 12h14',
  plus: 'M5 12h14m-7-7v14',
  reset: 'M3.5 4v6h6M4 10a8.4 8.4 0 1 1 .7 6',
  up: 'M7 10v11H3V10zm0 0 4-5 1-3c4 .3 2 6 2 7h5a2 2 0 0 1 2 2.5l-2 8a2 2 0 0 1-2 1.5H7',
  truck: 'M4 17H2V5h12v12H8m6-9h4l4 5v4h-2m-4 0h-2M8 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0m12 0a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
  returns: 'M4 10a8.5 8.5 0 1 1 1.6 7M4 4v6h6',
  card: 'M4 5h16q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V7q0-2 2-2M2 10h20M6 15h3',
  mail: 'M4 5h16q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V7q0-2 2-2M3 7l9 7 9-7',
  check: 'M4 12l5 5L20 6',
  box: 'm3 7 9-5 9 5v10l-9 5-9-5zm0 0 9 5 9-5m-9 5v10M7.5 4.5l9 5'
}

export default function Icon({name, size = 20}) {
  return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24"
    fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
    <path d={icons[name === 'down' ? 'up' : name]} transform={name === 'down' ? 'rotate(180 12 12)' : undefined}/>
  </svg>
}
