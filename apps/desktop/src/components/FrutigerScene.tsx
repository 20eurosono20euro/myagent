/**
 * Scena decorativa Frutiger Aero (direzione utente 2026-12-23: «È
 * NECESSARIO CHE INTRODUCI QUESTA GRAFICA»; round 2 dopo «è troppo una
 * merda»: ricchezza esecutiva, non clip-art pastello). Motivi originali
 * disegnati da zero in SVG, composizione a strati: cielo saturo, sole con
 * alone e lens flare, nuvole volumetriche, colline e prato lontani, acqua
 * con caustiche e schiuma, bolle glossy iridescenti (grandi sfocate in
 * primo piano), pesci tropicali dettagliati con scaglie e pinne
 * traslucide, foglie lucide con rugiada, scintille pixel 8-bit. Nessun
 * asset copiato da riferimenti o terzi, nessun logo. Puramente
 * decorativa: aria-hidden, pointer-events none, animazioni disattivate
 * con movimento ridotto (vedi styles/frutiger.css).
 */

function Bubble({
  cx,
  cy,
  r,
  className,
  blur,
}: {
  cx: number;
  cy: number;
  r: number;
  className?: string;
  blur?: boolean;
}) {
  return (
    <g className={className} filter={blur ? "url(#fa-blur-soft)" : undefined}>
      <circle cx={cx} cy={cy} r={r} fill="url(#fa-bubble)" />
      {/* Bordo rifrattivo: anello luminoso più forte in basso */}
      <circle
        cx={cx}
        cy={cy}
        r={r - 1.2}
        fill="none"
        stroke="rgba(255,255,255,0.9)"
        strokeWidth={Math.max(1.4, r * 0.035)}
      />
      <path
        d={`M ${cx - r * 0.72} ${cy + r * 0.62} A ${r * 0.96} ${r * 0.96} 0 0 0 ${cx + r * 0.72} ${cy + r * 0.62}`}
        fill="none"
        stroke="rgba(125,240,255,0.95)"
        strokeWidth={Math.max(2, r * 0.07)}
        strokeLinecap="round"
      />
      {/* Iridescenza: archi magenta/verde tenui ai lati */}
      <path
        d={`M ${cx - r * 0.92} ${cy - r * 0.1} A ${r * 0.93} ${r * 0.93} 0 0 1 ${cx - r * 0.45} ${cy - r * 0.8}`}
        fill="none"
        stroke="rgba(255,170,230,0.55)"
        strokeWidth={Math.max(1.6, r * 0.05)}
        strokeLinecap="round"
      />
      <path
        d={`M ${cx + r * 0.9} ${cy + r * 0.18} A ${r * 0.93} ${r * 0.93} 0 0 1 ${cx + r * 0.5} ${cy + r * 0.78}`}
        fill="none"
        stroke="rgba(150,255,190,0.55)"
        strokeWidth={Math.max(1.6, r * 0.05)}
        strokeLinecap="round"
      />
      {/* Highlight speculare principale + riflesso secondario */}
      <ellipse
        cx={cx - r * 0.38}
        cy={cy - r * 0.44}
        rx={r * 0.3}
        ry={r * 0.15}
        fill="rgba(255,255,255,0.98)"
        transform={`rotate(-34 ${cx - r * 0.38} ${cy - r * 0.44})`}
      />
      <ellipse
        cx={cx + r * 0.44}
        cy={cy + r * 0.5}
        rx={r * 0.16}
        ry={r * 0.07}
        fill="rgba(255,255,255,0.75)"
        transform={`rotate(-30 ${cx + r * 0.44} ${cy + r * 0.5})`}
      />
      <circle cx={cx - r * 0.12} cy={cy - r * 0.66} r={r * 0.055} fill="rgba(255,255,255,0.95)" />
    </g>
  );
}

function Fish({
  x,
  y,
  scale,
  flip,
  gradient,
  stripe,
  fin,
  className,
}: {
  x: number;
  y: number;
  scale: number;
  flip?: boolean;
  gradient: string;
  stripe: string;
  fin: string;
  className?: string;
}) {
  const bodyPath = "M-40 0 Q-20 -28 16 -26 Q46 -22 57 0 Q46 22 16 26 Q-20 28 -40 0 Z";
  return (
    <g
      className={className}
      transform={`translate(${x} ${y}) scale(${flip ? -scale : scale} ${scale})`}
      filter="url(#fa-fish-shadow)"
    >
      {/* Pinna caudale traslucida con raggi */}
      <path d="M-36 0 L-66 -26 Q-56 0 -66 26 Q-50 12 -36 0 Z" fill={fin} opacity="0.82" />
      <g stroke="rgba(255,255,255,0.55)" strokeWidth="1.6" strokeLinecap="round">
        <path d="M-40 -2 L-60 -18" />
        <path d="M-42 0 L-62 0" />
        <path d="M-40 2 L-60 18" />
      </g>
      {/* Pinne dorsale/ventrale traslucide */}
      <path d="M-10 -24 Q6 -44 28 -29 Q12 -20 -10 -24 Z" fill={fin} opacity="0.78" />
      <path d="M0 24 Q14 40 30 28 Q14 20 0 24 Z" fill={fin} opacity="0.78" />
      {/* Corpo con gradiente */}
      <path d={bodyPath} fill={gradient} />
      {/* Scaglie: archi ritagliati sul corpo */}
      <clipPath id={`fa-fish-clip-${x}-${y}`}>
        <path d={bodyPath} />
      </clipPath>
      <g
        clipPath={`url(#fa-fish-clip-${x}-${y})`}
        fill="none"
        stroke="rgba(255,255,255,0.4)"
        strokeWidth="1.7"
      >
        {[-26, -12, 2, 16].map((sx) =>
          [-18, -6, 6, 18].map((sy) => (
            <path key={`${sx}-${sy}`} d={`M${sx} ${sy} q7 6 0 12`} />
          )),
        )}
        {/* Strisce tropicali curve */}
        <path d="M-16 -28 Q-6 0 -16 28 L-3 29 Q7 0 -3 -29 Z" fill={stripe} stroke="none" opacity="0.92" />
        <path d="M19 -25 Q28 0 19 25 L30 21 Q37 0 30 -21 Z" fill={stripe} stroke="none" opacity="0.92" />
        {/* Ventre luminoso e dorso in ombra: volume */}
        <ellipse cx="4" cy="22" rx="42" ry="13" fill="rgba(255,255,255,0.42)" stroke="none" />
        <ellipse cx="2" cy="-24" rx="44" ry="11" fill="rgba(4,60,100,0.2)" stroke="none" />
      </g>
      {/* Branchia */}
      <path d="M34 -17 Q27 0 34 17" fill="none" stroke="rgba(4,60,100,0.35)" strokeWidth="2.2" strokeLinecap="round" />
      {/* Pinna pettorale */}
      <path d="M16 8 Q2 20 6 30 Q20 26 24 12 Z" fill={fin} opacity="0.85" />
      {/* Riflesso glossy sul dorso */}
      <ellipse cx="2" cy="-15" rx="30" ry="6.5" fill="rgba(255,255,255,0.6)" transform="rotate(-6 2 -15)" />
      {/* Bocca e occhio con riflesso */}
      <path d="M53 4 Q57 1 54 -3" fill="none" stroke="rgba(4,60,100,0.45)" strokeWidth="2" strokeLinecap="round" />
      <circle cx="43" cy="-5" r="5.4" fill="#ffffff" />
      <circle cx="44.6" cy="-5" r="3.2" fill="#062a42" />
      <circle cx="45.8" cy="-6.6" r="1.2" fill="#ffffff" />
      <circle cx="43.4" cy="-3.2" r="0.7" fill="rgba(255,255,255,0.9)" />
    </g>
  );
}

function Cloud({
  x,
  y,
  scale,
  opacity = 1,
}: {
  x: number;
  y: number;
  scale: number;
  opacity?: number;
}) {
  return (
    <g transform={`translate(${x} ${y}) scale(${scale})`} opacity={opacity}>
      {/* Ombra azzurra sotto: volume */}
      <g fill="rgba(125,196,245,0.55)">
        <ellipse cx="4" cy="20" rx="128" ry="30" />
        <ellipse cx="76" cy="8" rx="86" ry="26" />
        <ellipse cx="-72" cy="12" rx="70" ry="22" />
      </g>
      <g fill="rgba(255,255,255,0.96)">
        <ellipse cx="0" cy="8" rx="128" ry="32" />
        <ellipse cx="72" cy="-6" rx="88" ry="30" />
        <ellipse cx="-74" cy="-2" rx="72" ry="26" />
        <ellipse cx="8" cy="-20" rx="64" ry="28" />
      </g>
      <ellipse cx="-24" cy="-26" rx="52" ry="14" fill="rgba(255,255,255,0.95)" />
    </g>
  );
}

function LeafCluster({
  x,
  y,
  scale,
  flip,
}: {
  x: number;
  y: number;
  scale: number;
  flip?: boolean;
}) {
  const leaf = (rotate: number, s: number, fill: string) => (
    <g transform={`rotate(${rotate}) scale(${s})`}>
      <path d="M0 0 Q40 -52 104 -58 Q96 8 40 34 Q10 44 0 0 Z" fill={fill} />
      <path d="M6 -3 Q50 -30 96 -52" fill="none" stroke="rgba(255,255,255,0.7)" strokeWidth="3" strokeLinecap="round" />
      <g stroke="rgba(255,255,255,0.35)" strokeWidth="2" strokeLinecap="round">
        <path d="M30 -16 L22 4" />
        <path d="M52 -28 L44 -6" />
        <path d="M74 -40 L66 -18" />
      </g>
      <ellipse cx="42" cy="-24" rx="26" ry="7" fill="rgba(255,255,255,0.4)" transform="rotate(-24 42 -24)" />
      {/* Gocce di rugiada glossy */}
      <circle cx="46" cy="-18" r="6.5" fill="url(#fa-drop)" />
      <circle cx="70" cy="-34" r="4.4" fill="url(#fa-drop)" />
      <circle cx="28" cy="-6" r="3.6" fill="url(#fa-drop)" />
    </g>
  );
  return (
    <g transform={`translate(${x} ${y}) scale(${flip ? -scale : scale} ${scale})`}>
      {leaf(-14, 1.25, "url(#fa-leaf)")}
      {leaf(-46, 0.95, "url(#fa-leaf-light)")}
      {leaf(16, 0.85, "url(#fa-leaf)")}
    </g>
  );
}

/** Scintilla pixel 8-bit: croce di quadratini. */
function PixelSparkle({
  x,
  y,
  size,
  color,
}: {
  x: number;
  y: number;
  size: number;
  color: string;
}) {
  const s = size;
  return (
    <g fill={color} opacity="0.9">
      <rect x={x - s / 2} y={y - s * 1.5} width={s} height={s} />
      <rect x={x - s / 2} y={y - s / 2} width={s} height={s} />
      <rect x={x - s / 2} y={y + s / 2} width={s} height={s} />
      <rect x={x - s * 1.5} y={y - s / 2} width={s} height={s} />
      <rect x={x + s / 2} y={y - s / 2} width={s} height={s} />
    </g>
  );
}

export function FrutigerScene() {
  return (
    <svg
      className="frutiger-scene"
      aria-hidden="true"
      focusable="false"
      viewBox="0 0 1440 900"
      preserveAspectRatio="xMidYMid slice"
    >
      <defs>
        <linearGradient id="fa-sky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#1f9fe8" />
          <stop offset="30%" stopColor="#5ec8f7" />
          <stop offset="56%" stopColor="#a8e6fb" />
          <stop offset="78%" stopColor="#d2f4e4" />
          <stop offset="100%" stopColor="#b9efc4" />
        </linearGradient>
        <radialGradient id="fa-sun-halo" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="rgba(255,252,205,0.98)" />
          <stop offset="34%" stopColor="rgba(255,238,150,0.72)" />
          <stop offset="68%" stopColor="rgba(255,226,130,0.26)" />
          <stop offset="100%" stopColor="rgba(255,226,130,0)" />
        </radialGradient>
        <radialGradient id="fa-sun-core" cx="42%" cy="40%" r="68%">
          <stop offset="0%" stopColor="#fffef2" />
          <stop offset="58%" stopColor="#ffef9e" />
          <stop offset="100%" stopColor="#ffd94d" />
        </radialGradient>
        <radialGradient id="fa-bubble" cx="35%" cy="30%" r="82%">
          <stop offset="0%" stopColor="rgba(255,255,255,0.42)" />
          <stop offset="42%" stopColor="rgba(190,238,255,0.1)" />
          <stop offset="76%" stopColor="rgba(94,206,255,0.2)" />
          <stop offset="94%" stopColor="rgba(56,180,245,0.42)" />
          <stop offset="100%" stopColor="rgba(220,250,255,0.62)" />
        </radialGradient>
        <radialGradient id="fa-drop" cx="34%" cy="28%" r="80%">
          <stop offset="0%" stopColor="rgba(255,255,255,0.98)" />
          <stop offset="45%" stopColor="rgba(190,238,255,0.72)" />
          <stop offset="100%" stopColor="rgba(56,168,232,0.82)" />
        </radialGradient>
        <linearGradient id="fa-leaf" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#a4ec7e" />
          <stop offset="52%" stopColor="#3fbf5a" />
          <stop offset="100%" stopColor="#128a42" />
        </linearGradient>
        <linearGradient id="fa-leaf-light" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#cdf59a" />
          <stop offset="58%" stopColor="#67d96f" />
          <stop offset="100%" stopColor="#25a34e" />
        </linearGradient>
        <linearGradient id="fa-hill-far" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="rgba(150,231,170,0.88)" />
          <stop offset="100%" stopColor="rgba(74,196,110,0.92)" />
        </linearGradient>
        <linearGradient id="fa-hill-near" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#7ee787" />
          <stop offset="55%" stopColor="#34b455" />
          <stop offset="100%" stopColor="#128a42" />
        </linearGradient>
        <linearGradient id="fa-water" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="rgba(140,230,255,0.92)" />
          <stop offset="38%" stopColor="rgba(45,178,242,0.94)" />
          <stop offset="100%" stopColor="rgba(8,116,199,0.96)" />
        </linearGradient>
        <linearGradient id="fa-fish-orange" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#ffb35c" />
          <stop offset="52%" stopColor="#ff7a1f" />
          <stop offset="100%" stopColor="#e04e00" />
        </linearGradient>
        <linearGradient id="fa-fish-blue" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#5fd2ff" />
          <stop offset="52%" stopColor="#0e8fd6" />
          <stop offset="100%" stopColor="#075f9e" />
        </linearGradient>
        <linearGradient id="fa-fish-yellow" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#ffe97a" />
          <stop offset="52%" stopColor="#ffc61a" />
          <stop offset="100%" stopColor="#ef9200" />
        </linearGradient>
        <linearGradient id="fa-fish-teal" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#6ff2dd" />
          <stop offset="52%" stopColor="#12c2a8" />
          <stop offset="100%" stopColor="#078a78" />
        </linearGradient>
        <linearGradient id="fa-fish-pink" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#ffb3d9" />
          <stop offset="52%" stopColor="#ff6fb5" />
          <stop offset="100%" stopColor="#e03d8a" />
        </linearGradient>
        <filter id="fa-blur-soft" x="-30%" y="-30%" width="160%" height="160%">
          <feGaussianBlur stdDeviation="3.2" />
        </filter>
        <filter id="fa-blur-far" x="-30%" y="-30%" width="160%" height="160%">
          <feGaussianBlur stdDeviation="1.6" />
        </filter>
        <filter id="fa-fish-shadow" x="-40%" y="-60%" width="180%" height="220%">
          <feDropShadow dx="0" dy="7" stdDeviation="6" floodColor="#075f9e" floodOpacity="0.35" />
        </filter>
      </defs>

      {/* Cielo saturo */}
      <rect x="0" y="0" width="1440" height="900" fill="url(#fa-sky)" />

      {/* Sole: alone, nucleo, raggi tenui e lens flare diagonale */}
      <circle cx="1236" cy="104" r="300" fill="url(#fa-sun-halo)" />
      <g stroke="rgba(255,244,170,0.5)" strokeWidth="7" strokeLinecap="round">
        <path d="M1236 -8 L1236 26" />
        <path d="M1348 20 L1328 48" />
        <path d="M1124 20 L1144 48" />
        <path d="M1372 104 L1336 104" />
        <path d="M1100 104 L1136 104" />
      </g>
      <circle cx="1236" cy="104" r="58" fill="url(#fa-sun-core)" />
      <circle cx="1218" cy="86" r="18" fill="rgba(255,255,255,0.85)" />
      <g fill="none">
        <circle cx="1064" cy="238" r="34" stroke="rgba(255,255,255,0.4)" strokeWidth="9" />
        <circle cx="952" cy="322" r="17" stroke="rgba(170,240,255,0.5)" strokeWidth="6" />
        <circle cx="1132" cy="176" r="11" fill="rgba(255,240,170,0.55)" stroke="none" />
        <circle cx="878" cy="386" r="8" fill="rgba(255,200,230,0.5)" stroke="none" />
      </g>

      {/* Nuvole volumetriche a più profondità */}
      <g filter="url(#fa-blur-far)">
        <Cloud x={660} y={262} scale={0.55} opacity={0.5} />
        <Cloud x={1052} y={300} scale={0.5} opacity={0.6} />
      </g>
      <Cloud x={226} y={70} scale={0.95} />
      <Cloud x={936} y={40} scale={0.68} />
      <Cloud x={560} y={76} scale={0.46} opacity={0.85} />

      {/* Colline lontane e prato luminoso (strato lontano) */}
      <path
        d="M0 690 Q220 612 470 664 T940 650 T1440 672 L1440 900 L0 900 Z"
        fill="url(#fa-hill-far)"
        opacity="0.82"
      />
      <ellipse cx="330" cy="668" rx="300" ry="34" fill="rgba(255,255,255,0.34)" />
      <ellipse cx="1120" cy="656" rx="340" ry="30" fill="rgba(255,255,255,0.3)" />

      {/* Acqua: banda con onde, schiuma e caustiche */}
      <path
        d="M0 748 Q120 714 240 746 T480 746 T720 746 T960 746 T1200 746 T1440 746 L1440 900 L0 900 Z"
        fill="url(#fa-water)"
        opacity="0.88"
      />
      <g fill="none" stroke="rgba(255,255,255,0.85)" strokeLinecap="round">
        <path d="M0 748 Q120 714 240 746 T480 746 T720 746 T960 746 T1200 746 T1440 746" strokeWidth="5" />
        <path d="M60 792 Q180 766 300 790 T540 790 T780 790 T1020 790 T1260 790" strokeWidth="3.4" opacity="0.65" />
        <path d="M140 834 Q260 812 380 832 T620 832 T860 832 T1100 832 T1340 832" strokeWidth="3" opacity="0.5" />
      </g>
      {/* Caustiche: reticolo di archi luminosi sull'acqua */}
      <g fill="none" stroke="rgba(220,250,255,0.62)" strokeWidth="2.4" strokeLinecap="round">
        {([
          [150, 806], [330, 822], [520, 802], [700, 824], [880, 804], [1060, 822], [1240, 802],
          [240, 856], [450, 862], [650, 852], [850, 864], [1040, 854], [1230, 862],
        ] as [number, number][]).map(([cx, cy]) => (
          <path key={`${cx}-${cy}`} d={`M${cx - 52} ${cy} Q${cx} ${cy - 20} ${cx + 52} ${cy} Q${cx} ${cy + 14} ${cx - 52} ${cy}`} />
        ))}
      </g>
      <g fill="rgba(255,255,255,0.9)">
        <circle cx="212" cy="752" r="5" />
        <circle cx="238" cy="744" r="3.4" />
        <circle cx="742" cy="750" r="4.6" />
        <circle cx="1188" cy="748" r="5.4" />
        <circle cx="1216" cy="740" r="3.2" />
      </g>

      {/* Prato vicino sul bordo inferiore, con luce e fili d'erba */}
      <path
        d="M0 862 Q260 820 560 852 T1080 848 T1440 856 L1440 900 L0 900 Z"
        fill="url(#fa-hill-near)"
        opacity="0.96"
      />
      <path
        d="M0 862 Q260 820 560 852 T1080 848 T1440 856"
        fill="none"
        stroke="rgba(255,255,255,0.75)"
        strokeWidth="4"
        strokeLinecap="round"
      />
      <g stroke="rgba(255,255,255,0.6)" strokeWidth="2.6" strokeLinecap="round" fill="none">
        <path d="M110 884 q5 -20 15 -28" />
        <path d="M142 886 q-2 -18 -12 -26" />
        <path d="M470 878 q5 -20 15 -28" />
        <path d="M918 876 q5 -20 15 -28" />
        <path d="M1252 880 q-3 -19 -13 -27" />
        <path d="M1330 884 q5 -18 14 -25" />
      </g>

      {/* Bolle lontane piccole */}
      <Bubble cx={700} cy={212} r={26} className="fa-float" />
      <Bubble cx={764} cy={304} r={15} className="fa-float fa-float--slow" />
      <Bubble cx={472} cy={118} r={18} className="fa-float" />
      <Bubble cx={560} cy={420} r={13} className="fa-float fa-float--slow" />
      <Bubble cx={884} cy={470} r={19} className="fa-float" />
      <Bubble cx={356} cy={330} r={12} className="fa-float fa-float--slow" />

      {/* Pesci dettagliati, alcuni dentro bolle grandi */}
      <Fish x={1152} y={336} scale={1.02} gradient="url(#fa-fish-orange)" stripe="#ffffff" fin="#ffb35c" className="fa-swim" />
      <Fish x={196} y={456} scale={0.82} flip gradient="url(#fa-fish-blue)" stripe="#ffe45e" fin="#5fd2ff" className="fa-swim fa-swim--slow" />
      <Fish x={1304} y={640} scale={0.66} flip gradient="url(#fa-fish-yellow)" stripe="#0e6fd9" fin="#ffe97a" className="fa-swim" />
      <Fish x={330} y={700} scale={0.56} gradient="url(#fa-fish-teal)" stripe="#ffffff" fin="#6ff2dd" className="fa-swim fa-swim--slow" />
      <Fish x={1018} y={556} scale={0.5} gradient="url(#fa-fish-pink)" stripe="#ffffff" fin="#ffb3d9" className="fa-swim" />

      {/* Bolle grandi glossy in primo piano */}
      <Bubble cx={1152} cy={336} r={108} className="fa-float fa-float--slow" />
      <Bubble cx={1018} cy={556} r={62} className="fa-float" />
      <Bubble cx={186} cy={428} r={78} className="fa-float" />
      <Bubble cx={306} cy={572} r={40} className="fa-float fa-float--slow" />
      <Bubble cx={92} cy={646} r={48} className="fa-float" />
      <Bubble cx={1332} cy={452} r={56} className="fa-float fa-float--slow" />
      <Bubble cx={1246} cy={712} r={34} className="fa-float" />

      {/* Foglie lucide con rugiada agli angoli */}
      <LeafCluster x={-18} y={884} scale={1.35} />
      <LeafCluster x={1458} y={890} scale={1.5} flip />
      <LeafCluster x={96} y={902} scale={0.95} />

      {/* Bokeh e scintille pixel 8-bit */}
      <g fill="rgba(255,255,255,0.5)">
        <circle cx="640" cy="96" r="9" />
        <circle cx="416" cy="238" r="6" />
        <circle cx="1210" cy="520" r="7" />
        <circle cx="150" cy="262" r="5" />
      </g>
      <PixelSparkle x={646} y={150} size={7} color="#ffffff" />
      <PixelSparkle x={1096} y={428} size={6} color="#bff3ff" />
      <PixelSparkle x={262} y={618} size={6} color="#d8ffd8" />
      <PixelSparkle x={1368} y={238} size={7} color="#fff3b0" />
      <PixelSparkle x={520} y={540} size={5} color="#ffffff" />

      {/* Bolle enormi sfocate ai bordi: profondità da collage */}
      <Bubble cx={-36} cy={300} r={118} blur />
      <Bubble cx={1476} cy={640} r={132} blur />
      <Bubble cx={720} cy={-58} r={96} blur />
    </svg>
  );
}
