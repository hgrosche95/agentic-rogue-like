import { ArtifactIcon } from "./ArtifactIcon";

// Keep the same glyph as the player's artifact shelf inside a socketed chip.
export function ArtifactModule({ id }: { id: string }) {
  return (
    <span className="artifact-badge is-large artifact-module" aria-hidden="true">
      <svg className="module-case" viewBox="0 0 32 28" shapeRendering="crispEdges">
        <path fill="#100d20" d="M3 2h26v24H3z" />
        {[4, 9, 14, 19, 24].map((x) => (
          <path key={x} fill="#e1a553" d={`M${x} 0h3v4h-3zM${x} 24h3v4h-3z`} />
        ))}
        <path fill="#765076" d="M2 4h28v20H2z" />
        <path fill="#d49b87" d="M2 4h28v1H3v18H2z" />
        <path fill="#473455" d="M29 5h1v19H3v-1h26z" />
        <path fill="#191426" d="M5 6h22v16H5z" />
        <path fill="#8affce" d="M6 7h2v1H6z" />
        <path fill="#a17791" d="M24 19h2v2h-2z" />
      </svg>
      <ArtifactIcon id={id} size={32} />
    </span>
  );
}
