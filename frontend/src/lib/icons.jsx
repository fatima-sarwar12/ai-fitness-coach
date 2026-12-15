// Simple original line icons (stick figures), drawn for this project.
const PATHS = {
  auto: <><path d="M12 3v3M12 18v3M3 12h3M18 12h3M6 6l2 2M16 16l2 2M18 6l-2 2M8 16l-2 2" /><circle cx="12" cy="12" r="3.2" /></>,
  squat: <><circle cx="13" cy="4.5" r="2" /><path d="M12 8l-2 6h6v6M10 14l-4 2v4M12 9h7" /></>,
  push_up: <><circle cx="19" cy="9" r="2" /><path d="M3 17l13-5M16 12v7M6 16l-1 3M2 20h20" /></>,
  biceps_curl: <><circle cx="10" cy="4.5" r="2" /><path d="M10 8v7l-3 6M10 15l3 6M10 9l3 4 4-3" /><path d="M16 8l3 3" strokeWidth="3.5" /></>,
  upload: <><path d="M12 16V5M7 10l5-5 5 5M4 17v3h16v-3" /></>,
  camera: <><rect x="3" y="6" width="13" height="12" rx="3" /><path d="M16 11l5-3v8l-5-3z" /></>,
  chart: <><path d="M4 20V11M10 20V5M16 20v-7M22 20H2" /></>,
  bolt: <path d="M13 2L4 14h6l-1 8 9-12h-6z" />,
  sun: <><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5L19 19M19 5l-1.5 1.5M6.5 17.5L5 19" /></>,
  volume: <><path d="M4 9.500v5h4l5 4v-13l-5 4z" /><path d="M16.500 9a4 4 0 010 6M19 6.500a8 8 0 010 11" /></>,
  mute: <><path d="M4 9.500v5h4l5 4v-13l-5 4z" /><path d="M17 9.500l5 5M22 9.500l-5 5" /></>,
  moon: <path d="M20 14.5A8 8 0 019.500 4a8 8 0 1010.500 10.500z" />,
}

export default function Icon({ name, size = 22 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
         strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {PATHS[name]}
    </svg>
  )
}
