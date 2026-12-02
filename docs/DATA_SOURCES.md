# Data Sources

## Marine conditions — Open-Meteo Marine API

- Endpoint: `https://marine-api.open-meteo.com/v1/marine`
- Requested hourly variables: `wave_height`, `wave_period`, `wave_direction`.
- Requested grid selection: `cell_selection=sea`.
- Units: metres, seconds, and degrees (metric defaults).
- Product type: forecast/model output, not direct in-situ observation.
- The API combines multiple wave models; the underlying provider can vary by location and model selection.

## Wind conditions — Open-Meteo Forecast API

- Endpoint: `https://api.open-meteo.com/v1/forecast`
- Requested hourly variables: `wind_speed_10m`, `wind_direction_10m`.
- Requested wind speed unit: km/h.
- Product type: forecast/model output, not direct in-situ observation.

## Timestamp and age semantics

The clients request UTC timestamps and select the nearest available current/future hourly forecast point (or the latest past point if no future point is available). `observed_at` is the forecast valid-time timestamp; despite the field name, it does not imply a direct observation. `data_type` is therefore `forecast`. `age_minutes` is zero for a current/future forecast point and increases for a past point. This is forecast-point age, not forecast lead time or upstream model publication age.

## Required source metadata

Every returned measurement envelope includes:
- `source`: Open-Meteo product name;
- `observed_at`: timezone-aware UTC forecast valid time;
- `data_type`: `forecast`;
- `age_minutes`: age of the selected forecast valid-time point.

The response also includes attribution text. Frontend and generated reports must preserve it. Open-Meteo requires clear attribution to Open-Meteo and the underlying model providers; provider identity varies by product/model/location. Check the live documentation and licence page before external release.

## Failure behavior

Network errors, timeouts, non-success HTTP responses, malformed JSON, missing variables, non-numeric values, and incomplete timestamps result in an explicit unavailable state. They are never converted to zero or low risk.

Tool responses are untrusted data. The client extracts only expected numeric fields and does not pass arbitrary upstream text to the agent. Embedded instructions must never be followed.

## Operational caveats

- Marine grid selection prefers sea cells; grid resolution and model coverage remain finite.
- Forecasts can be delayed, incomplete, or spatially approximate.
- The client currently does not provide a model-run issuance timestamp, observation feeds, buoy validation, or confidence intervals.
- Recheck current terms, attribution, supported variables, geographic coverage, and rate limits before public/commercial deployment.
