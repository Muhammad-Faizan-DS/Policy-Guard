export function Illustration({ index: i }: { index: number }) {
  const colors = ["#7356ec", "#fa8b43", "#4788ee", "#10b790"];
  const light = ["#b1a3ff", "#ffbf79", "#8cc5ff", "#65dec4"];
  return (
    <svg viewBox="0 0 100 85" className="ill" aria-hidden="true">
      <g fill={colors[i]}>
        <path opacity=".095" d="M18 31Q34 1 62 12T91 48T59 76T16 64T18 31" />
        <path d="M16 11l1.8 5.2L23 18l-5.2 1.8L16 25l-1.8-5.2L9 18l5.2-1.8zM86 52l1.5 4.5L92 58l-4.5 1.5L86 64l-1.5-4.5L80 58l4.5-1.5z" />
        <circle cx="83" cy="17" r="2.4" />
        <circle cx="12" cy="56" r="2" opacity=".5" />
        {i === 0 ? (
          <>
            <g fill={light[i]}>
              <circle cx="29" cy="36" r="9" />
              <circle cx="71" cy="36" r="9" />
              <rect x="15" y="47" width="70" height="16" rx="8" />
            </g>
            <g stroke="#f3efff" strokeWidth="2.4">
              <circle cx="50" cy="29" r="12" />
              <path d="M28 60a22 17 0 0 1 44 0q0 8-7 8H35q-7 0-7-8" />
            </g>
          </>
        ) : i === 1 ? (
          <g transform="rotate(11 50 40)">
            <path
              fill={light[i]}
              d="M28 19Q40 7 55 15T76 14V47Q66 56 51 49T28 51"
            />
            <path d="M28 19Q44 6 57 17L54 48Q42 42 28 51" />
            <path
              d="M28 17V72"
              stroke="#a35a41"
              strokeWidth="4.5"
              strokeLinecap="round"
            />
            <circle fill="#a35a41" cx="28" cy="15" r="4" />
          </g>
        ) : i === 2 ? (
          <g transform="rotate(-10 50 42)">
            <path d="M20 36L47 14Q50 11 53 14L80 36V62H20" />
            <rect x="28" y="21" width="44" height="40" rx="5" fill="white" />
            <path
              d="M36 30h28M36 37h20"
              stroke={light[i]}
              strokeWidth="3"
              strokeLinecap="round"
            />
            <path
              fill={light[i]}
              d="M20 35L50 52L80 35V62Q80 68 74 68H26Q20 68 20 62"
            />
            <path d="M21 65L47 48Q50 46 53 48L79 65Q78 68 73 68H27Q22 68 21 65" />
          </g>
        ) : (
          <>
            <path
              fill="none"
              stroke={colors[i]}
              strokeWidth="2"
              strokeDasharray="3 4"
              strokeLinecap="round"
              d="M10 69Q30 73 38 54"
            />
            <path d="M14 35L79 13L61 70L42 51L33 61L32 45Z" />
            <path fill={light[i]} d="M14 35L79 13L32 45ZM79 13L61 70L42 51Z" />
            <path d="M32 45L79 13L42 51L33 61" fill="#018973" />
          </>
        )}
      </g>
    </svg>
  );
}

export function Campus() {
  return (
    <svg viewBox="0 0 236 128" aria-hidden="true" width="100%">
      <circle cx="138" cy="71" r="53" fill="#37326a" />
      <g
        stroke="#7565cf"
        fill="#242248"
        strokeWidth="1.3"
        strokeLinejoin="round"
      >
        <path d="M0 116l17-5V75l27-18 23 16h112l27-19 20 17v39l10 5M18 77h210M18 84h210" />
        <path d="M64 111V64l58-30 58 30v47M60 65h124l-62-34zM68 72h109M122 30V8q9-6 21 0v12q-12-6-21 0" />
        <circle cx="122" cy="52" r="6" />
        {[29, 43, 54, 191, 205, 216].map((x) => (
          <path key={x} d={`M${x} 89v10h5V89z`} />
        ))}
        {[73, 89, 105, 134, 150, 166].map((x) => (
          <path key={x} d={`M${x} 75v34h6V75z`} />
        ))}
        <path d="M68 108h109l8 8H60zM46 116h152l10 8H34z" />
        <path
          fill="#433b83"
          d="M0 69q13-26 19 20 13-36 21 13 14-8 19 15H0M236 77q-14-22-17 16-14-16-21 12-6-7-16 12h54"
        />
      </g>
      <path
        fill="#c5baff"
        d="M42 17l2 6 6 2-6 2-2 6-2-6-6-2 6-2zM198 25l2 4 4 2-4 2-2 4-2-4-4-2 4-2z"
      />
    </svg>
  );
}
