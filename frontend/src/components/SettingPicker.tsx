import { useState } from "react";
import { SETTING_LABELS } from "../settings";

const MAX_CUSTOM_SETTING_LENGTH = 40;

export function SettingPicker({
  settings,
  selected,
  onSelect,
  disabled,
}: {
  settings: string[];
  selected: string;
  onSelect: (setting: string) => void;
  disabled: boolean;
}) {
  const [isCustom, setIsCustom] = useState(false);
  const [customValue, setCustomValue] = useState("");

  function pickPreset(setting: string) {
    setIsCustom(false);
    onSelect(setting);
  }

  function pickCustom() {
    setIsCustom(true);
    onSelect(customValue);
  }

  function changeCustomValue(value: string) {
    setCustomValue(value);
    onSelect(value);
  }

  return (
    <div className="setting-picker world-picker">
      <p className="setting-picker-label">Choose a world</p>
      <div className="choice-buttons" role="group" aria-label="World">
        {settings.map((setting) => (
          <button
            key={setting}
            disabled={disabled}
            aria-pressed={!isCustom && setting === selected}
            className={!isCustom && setting === selected ? "is-selected" : undefined}
            onClick={() => pickPreset(setting)}
          >
            {SETTING_LABELS[setting] ?? setting}
          </button>
        ))}
        <button
          disabled={disabled}
          aria-pressed={isCustom}
          className={isCustom ? "is-selected" : undefined}
          onClick={pickCustom}
        >
          Custom...
        </button>
      </div>
      <p className="mode-hint">The AI creates enemies and events for your world.</p>
      {isCustom && (
        <input
          className="custom-setting-input"
          type="text"
          aria-label="Custom world"
          placeholder="e.g. underwater steampunk city"
          maxLength={MAX_CUSTOM_SETTING_LENGTH}
          value={customValue}
          disabled={disabled}
          onChange={(e) => changeCustomValue(e.target.value)}
          autoFocus
        />
      )}
    </div>
  );
}
