function Spruce() {
  return <svg className="fir" viewBox="-180 0 360 510">
    <defs>
      <linearGradient id="pine" x2=".9" y2=".5">
        <stop stopColor="#48e3bc"/><stop offset=".55" stopColor="#079e91"/><stop offset="1" stopColor="#036078"/>
      </linearGradient>
      <linearGradient id="frost" x2=".8" y2=".6">
        <stop stopColor="white"/><stop offset="1" stopColor="#a2dbff"/>
      </linearGradient>
      <radialGradient id="gold"><stop stopColor="#ffed94"/><stop offset="1" stopColor="#ffc04a" stopOpacity="0"/></radialGradient>
    </defs>
    <ellipse cy="478" rx="143" ry="13" fill="#506cbe" opacity=".38"/>
    <rect x="-19" y="403" width="38" height="74" rx="10" fill="#633855"/>
    {[3,2,1,0].map(i=><g key={i} transform={`translate(0 ${58+82*i}) scale(${.45+.18*i} ${.71+.09*i})`}>
      <path fill="url(#pine)" d="M-14 0Q-50 58-145 118C-178 141-135 166-84 150Q-44 184 0 158Q44 184 84 150C135 166 178 141 145 118Q50 58 14 0Q0-18-14 0"/>
      <path fill="#054760" opacity=".38" d="M-100 66Q0 140 100 66L0-13Z"/>
      <path fill="url(#frost)" d="M-14 0Q-50 58-145 118Q-171 132-152 145Q-127 145-110 126Q-90 115-86 128Q-79 146-63 132Q-33 102-14 125Q3 145 23 123Q45 106 69 128Q84 141 96 126Q107 115 130 137Q148 150 156 139Q159 129 145 118Q50 58 14 0Q0-18-14 0"/>
    </g>)}
    {[0,1,2,3].map(i=>{
      const w=43+i*24
      return <g key={i} transform={`translate(0 ${114+i*88}) rotate(${i%2? -6:6})`}>
        <path d={`M${-w} 0 Q0 57 ${w} 0`} fill="none" stroke="#175069" strokeWidth="2"/>
        {Array.from({length:5+i*3},(_,j)=>{
          const t=j/(4+i*3)
          const color=['#ffdb56','#fc567f','#89faff','#ffa347'][(i+j)%4]
          return <g key={j} transform={`translate(${w*(2*t-1)} ${114*t*(1-t)+4})`}>
            <circle r="6" fill={color}/>
            <g className="bulb" style={{animationDelay:-j*.84-i*.33+'s'}}>
              <circle r="15" fill={color} opacity=".32"/><circle r="3.6" fill="#fffce6"/>
            </g>
          </g>
        })}
      </g>
    })}
    <circle className="bulb" cy="49" r="49" fill="url(#gold)"/>
    <path fill="#ffcf45" stroke="#ffe995" strokeWidth="4" strokeLinejoin="round" d="M0 15 10 37 34 40 16 57 21 81 0 69-21 81-16 57-34 40-10 37Z"/>
    <path fill="#fff3a1" d="M0 15V50L-34 40-10 37Z"/>
  </svg>
}

export function Winter() {
  return <div className="landscape" aria-hidden="true">
    <div className="moon"/>
    <svg className="hills" viewBox="0 0 1440 340" preserveAspectRatio="none">
      <path fill="#496bb0" d="M0 44Q300 243 670 190T1440 23V340H0Z"/>
      <path fill="#779be0" d="M0 155Q260 75 678 229T1440 90V340H0Z"/>
      <path fill="#abc9ff" d="M0 125Q600 350 1100 191Q1330 123 1440 174V340H0Z"/>
      <path fill="#e1f1ff" d="M0 206Q300 120 650 255T1440 206V340H0Z"/>
    </svg>
    <svg className="village" viewBox="0 0 360 180">
      {[12,48,238,273,310].map((x,i)=><g key={x} transform={`translate(${x} 152) scale(${1-i%3*.19})`}>
        <path fill="#265792" d="M0 0L30-133 60 0Z"/><path fill="#b7deff" d="M16-70L30-133 44-70 30-84Z"/>
      </g>)}
      {[70,154].map((x,i)=><g key={x} transform={`translate(${x} ${86-i*31}) scale(${.82+i*.35})`}>
        <rect x="54" y="-18" width="13" height="36" fill="#8a445a"/>
        <path fill={i?'#db5560':'#9168b6'} d="M0 26L40-13 80 26V80H0Z"/>
        <path fill="none" stroke="white" strokeWidth="12" strokeLinecap="round" strokeLinejoin="round" d="M-5 28L40-14 85 28"/>
        <path fill="#ffdf82" d="M13 35h16v22H13Z M51 35h16v22H51Z"/>
      </g>)}
      <ellipse cx="163" cy="156" rx="216" ry="17" fill="#e1f1ff"/>
    </svg>
    <Spruce/>
    {Array.from({length:64},(_,i)=><i key={i} style={{left:(i*61.8)%100+'%',width:2+i%4,animationDuration:10+i%9+'s',animationDelay:-i*3.71+'s'}}/>)}
  </div>
}
