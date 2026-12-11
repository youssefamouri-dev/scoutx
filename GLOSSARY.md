# ScoutX

ScoutX helps users explore football player market values and organize saved forecasts.

## Language

**Player catalog**:
A searchable set of players with dated market-value observations and any available player details.

**Player snapshot**:
A player's last known market value in euros and any accompanying details as of a specific date.

**Baseline forecast**:
A market-value estimate that carries the amount from a **Player snapshot** forward to the forecast date unchanged.
_Avoid_: Live forecast

**Model forecast**:
A market-value estimate produced by the trained ExtraTrees model (`extratrees-v1`, see `docs/model-card.md`) from a **Player snapshot** about six months before the forecast date. Always an estimate with substantial error.

**Private collection**:
A user-owned list of saved forecasts that only its owner can open or change.
