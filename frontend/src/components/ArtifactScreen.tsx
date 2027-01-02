import { useEffect } from "react";
import type { Artifact } from "../api";
import { sfx } from "../audio";
import { pickClass, useOverlayPick } from "../overlayStage";
import { ArtifactModule } from "./ArtifactModule";
import { RichText } from "./RichText";

export function ArtifactScreen({
  offer,
  owned,
  disabled,
  onPick,
}: {
  offer: Artifact[];
  owned: number;
  disabled: boolean;
  onPick: (artifactIndex: number) => void;
}) {
  const { picked, pick } = useOverlayPick();
  useEffect(() => {
    sfx.play("reward_open");
  }, []);

  return (
    <div className="reward-screen artifact-screen">
      <div className="room-heading">
        <h2>Choose an artifact</h2>
        <b>{owned} installed</b>
      </div>
      <p className="reward-hint">Install one passive effect for the rest of the run.</p>
      <div className="artifact-offer">
        {offer.map((artifact, index) => (
          <button
            key={artifact.id}
            className={`artifact-card${pickClass(picked, index)}`}
            style={{ animationDelay: `${index * 90}ms` }}
            disabled={disabled}
            onMouseEnter={() => sfx.play("hover")}
            onClick={() => {
              sfx.play("reward_pick");
              pick(index);
              onPick(index);
            }}
          >
            <ArtifactModule id={artifact.id} />
            <span className="artifact-name">{artifact.name}</span>
            <span className="artifact-description">
              <RichText text={artifact.description} />
            </span>
          </button>
        ))}
      </div>
    </div>
  );
}
