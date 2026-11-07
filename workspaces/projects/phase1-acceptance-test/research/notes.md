# Research notes: How GPS works

## Scope

Explain the GPS-specific mechanism behind a smartphone location estimate for a general audience,
without implying that every phone's complete location service is GPS-only.

## Key explanation

Satellites broadcast timing and orbital-position information. A receiver compares transmitted and
arrival timing to estimate distances. Distances to multiple known satellite positions constrain the
receiver's location; a fourth measurement helps solve receiver-clock time as well as the three
spatial dimensions.

## Caveats

Accuracy depends on conditions. Buildings, trees, reflected signals, atmospheric effects, satellite
geometry, and receiver design can all affect the result. The package deliberately avoids promising a
fixed smartphone accuracy.

## Source handling

Source metadata and claim mappings are preserved in `sources.json`. The ESA source is used for the
general satellite-navigation geometry explanation, while GPS.gov and NASA sources support the GPS
and smartphone framing.
