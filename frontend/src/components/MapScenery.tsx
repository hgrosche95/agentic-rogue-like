import { memo, useId } from "react";
import type { Character, NodeType } from "../api";

// Fixed coordinates keep the skyline still while the player explores routes.
export const MapScenery = memo(function MapScenery({ width, height, model }: {
  width: number; height: number; model: boolean;
}) {
  const id = useId();
  return (
    <g pointerEvents="none" aria-hidden="true">
      <defs>
        <linearGradient id={id + "sky"} x2="0" y2="1">
          <stop stopColor={model ? "#070923" : "#100c2b"} />
          <stop offset=".68" stopColor={model ? "#1b224d" : "#35215f"} />
          <stop offset="1" stopColor={model ? "#094255" : "#774291"} />
        </linearGradient>
        <pattern id={id + "windows"} patternUnits="userSpaceOnUse" width="22" height="32">
          <path fill="#9e70ca" d="M3 3h3v3H3zM10 3h3v3h-3zM3 17h3v3H3zM10 24h3v3h-3z" />
          <path fill="#ffae72" d="M10 10h3v3h-3zM3 24h3v3H3z" />
        </pattern>
        <clipPath id={id + "bounds"}><rect width={width} height={height} /></clipPath>
      </defs>
      <g clipPath={`url(#${id}bounds)`}>
        <rect width={width} height={height} fill={`url(#${id}sky)`} />
        {Array.from({ length: Math.ceil(width * height / 1900) }, (_, i) => (
          <rect key={i} x={(i * 193 + 31) % width} y={(i * i * 7 + i * 43) % height}
            width={i % 7 ? 1 : 2} height={i % 7 ? 1 : 2} fill="#b9affe" opacity=".55" />
        ))}
        {model ? (
          <g stroke="#62e7f2" strokeWidth="1" fill="#9cedff" opacity=".22">
            {Array.from({ length: Math.ceil(height / 72) }, (_, row) =>
              Array.from({ length: Math.ceil(width / 90) }, (_, col) => {
                const x = col * 90 + (row % 2) * 45;
                const y = row * 72 + 14;
                return <g key={row + "-" + col} transform={`translate(${x} ${y})`}>
                  <path d="M-45 72L0 0L45 72M0 0H90" fill="none" />
                  <circle r="3" /><circle className="city-beacon" r="8" fill="none" />
                </g>;
              }))}
          </g>
        ) : (
          <g shapeRendering="crispEdges">
            {[0, 1, 2].map(layer => {
              const step = 25 + layer * 14;
              return <g key={layer} fill={["#392961", "#221940", "#100e2b"][layer]}>
                {Array.from({ length: Math.ceil(width / step) + 1 }, (_, i) => {
                  const high = (i * 37 + i * i * 3 + layer * 17) % 79;
                  const y = Math.floor(height * (0.46 + layer * 0.21) - high * 0.86);
                  return <g key={i} transform={`translate(${i * step - 11} ${y})`}>
                    <rect width={step - 2} height={height} />
                    <path d="M4 0v-6h10v6M8 -6v-13h2v13" />
                    <rect x={step - 9} width="7" height={height} fill="#100b29" opacity=".4" />
                    <rect x="3" y="5" width={step - 14} height={height} fill={`url(#${id}windows)`} opacity={0.09 + layer * 0.13} />
                    {i % 3 === 1 && <rect className="city-beacon" x="7" y="-21" width="4" height="3" fill="#ff6399" />}
                  </g>;
                })}
              </g>;
            })}
            <path d={`M0 ${height - 13}l${width} -35`} stroke="#100c26" strokeWidth="8" />
            <path className="city-traffic" d={`M0 ${height - 15}l${width} -35`} stroke="#f49765" strokeWidth="2" strokeDasharray="9 3 9 3 9 130" />
          </g>
        )}
      </g>
    </g>
  );
});

// The supporting towers are below the route layer, never over a connection.
export function Tower({ x, y, height }: { x: number; y: number; height: number }) {
  return <g transform={`translate(${x} ${y})`} pointerEvents="none" aria-hidden="true" shapeRendering="crispEdges">
    <rect x="-16" width="32" height={height} fill="#0c0922" />
    <rect x="-13" width="20" height={height} fill="#1e1941" />
    <rect x="9" width="4" height={height} fill="#332850" />
    {Array.from({ length: Math.floor((height - 20) / 17) }, (_, i) =>
      <path key={i} transform={`translate(-10 ${20 + 17 * i})`} fill={i % 3 ? "#54477a" : "#df9267"}
        d="M0 0h3v4H0zM6 0h3v4H6zM12 0h3v4h-3z" />)}
  </g>;
}

function Landmark({ type }: { type: NodeType }) {
  switch (type) {
    case "shop":
      return <>
        <path fill="#261734" stroke="#09071a" strokeWidth="3" d="M-13 0v-22h26V0z" />
        <path fill="#ffcf62" d="M-11 -24h22l6 10v4h-34v-4zM-11 -5h22v4h-22z" />
        <path fill="#e17b38" d="M-8 -24h5l-2 14h-7zM3 -24h5l4 14H5z" />
        <path fill="#fff1a7" d="M-10 -23h20v2h-20zM-7 -9h4v4h-4z" />
      </>;
    case "rest":
      return <>
        <path stroke="#120e24" strokeWidth="6" d="M-11 -1L10 -6M-10 -6L11 -1" />
        <path stroke="#d88f50" strokeWidth="3" d="M-11 -1L10 -6M-10 -6L11 -1" />
        <g className="city-fire">
          <path fill="#31ef9b" d="M-7 -6v-4h-3v-8h4v-6h3v5h3v-12h3v5h3v7h3v10H6v3z" />
          <path fill="#e8ff95" d="M-4 -6v-7h3v-5h3v5h3v7z" />
        </g>
      </>;
    case "elite":
      return <g fill="#ff6097" stroke="#120b25" strokeWidth="2">
        <path d="M-12 -11v-13h4v-4H8v4h4v13H7v6H-7v-6z" />
        <path fill="#291030" stroke="none" d="M-8 -20h6v6h-6zM2 -20h6v6H2zM-4 -8h2v4h-2zM2 -8h2v4H2z" />
      </g>;
    case "boss":
      return <>
        <path fill="#271239" stroke="#09061a" strokeWidth="3" d="M-20 1v-26h5v-8h6v-5H9v5h6v8h5V1z" />
        <path fill="#bb3489" d="M-18 0v-22h3V0zM15 0v-22h3V0zM-7 0v-6H7v6zM-9 -34H9v3H-9z" />
        <path className="city-crown" fill="#ff4cb4" d="M-12 -24l7 6 5-10 5 10 7-6-2 14h-20z" />
      </>;
    default:
      return <>
        <path fill="#0c0a23" stroke="#766498" strokeWidth="2" d="M-13 -27h26v23h-26zM-8 -4v5M8 -4v5" />
        <path fill="var(--c)" d={type === "event"
          ? "M-6 -23H6v9H2v3h-4v-6h4v-3h-4v2h-4zM-2 -10h4v3h-4z"
          : "M-9 -24h4L9 -10v3H6L-9 -21zM9 -24H5L-9 -10v3h3L9 -21zM-10 -14l7 7h3l-10 -10zM10 -14L3 -7H0l10 -10z"} />
      </>;
  }
}

export function Station({ type, model, current, visited }: {
  type: NodeType; model: boolean; current: boolean; visited: boolean;
}) {
  return <g shapeRendering="crispEdges">
    <rect fill="transparent" x="-26" y="-32" width="52" height="51" />
    <path fill="#100c26" stroke="#08061b" strokeWidth="3" d="M-23 0l9 -7h28l9 7v9l-9 7h-28l-9 -7z" />
    <path fill={model ? "#176076" : "#514274"} stroke={model ? "#62cfdf" : "#ac94ca"} strokeWidth="2"
      d="M-23 0l9 -7h28l9 7-9 7h-28z" />
    <path fill="var(--c)" d="M-6 10h4v3h-4zM1 10h5v3H1z" />
    {model && <path fill="#89f8ff" d="M-8 19H8l-8 6z" />}
    {!current && <Landmark type={type} />}
    {visited && <path stroke="#58fcff" strokeWidth="3" fill="none" d="M9 5l4 4 9-10" />}
  </g>;
}

export function Traveller({ hero }: { hero: Character }) {
  const coder = hero === "vibe_coder";
  return <g className="city-hero" shapeRendering="crispEdges">
    <path className="city-foot" fill="#06041a" d="M-6 0h5v5h-5z" />
    <path className="city-foot" fill="#06041a" d="M2 0h5v5H2z" />
    <path fill="#08061e" d="M-8 2v-13h2v-4h-4v-11h4v-4H7v4h4v11H6v4h2V2z" />
    <path fill={coder ? "#ad74ff" : "#e4e6ff"} d="M-6 -10h12v10h-4v-6h-4V0h-4z" />
    <path fill="#eca67e" d="M-5 -22H8v8H-5z" />
    <path fill="#100c25" d="M0 -21h2v4H0zM6 -21h2v4H6z" />
    <path fill={coder ? "#6140a6" : "#faf6ff"} d="M-10 -19v-5h-3v-3h6v-5h5v3h6v-3h3v5h4v5H-4v5h-3v-2z" />
    <path fill="#52efff" d="M-2 -12h4v4h-4z" />
  </g>;
}
