import { useRef, useState } from 'react'

// plays the spoken feedback; replaces the browser's grey audio bar
export default function VoiceButton({ audio }) {
  const player = useRef(null)
  const [playing, setPlaying] = useState(false)
  return (
    <>
      <audio ref={player} autoPlay src={`data:audio/mp3;base64,${audio}`}
             onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)} onEnded={() => setPlaying(false)} />
      <button type="button" className={`voicebtn ${playing ? 'playing' : ''}`}
              onClick={() => (playing ? player.current.pause() : player.current.play())}>
        <span className="eq" aria-hidden="true"><i /><i /><i /><i /></span>
        {playing ? 'Pause voice' : 'Play voice'}
      </button>
    </>
  )
}
