# How Does GPS Find You?

Your phone can pinpoint your location almost anywhere on Earth—but how does that blue dot find you?

GPS satellites orbiting Earth broadcast radio signals with their exact positions and precise timestamps from onboard atomic clocks. Your phone only receives these signals; it never sends anything back to GPS satellites.

Your phone measures each signal’s travel time. At the speed of light, that gives an apparent distance called a pseudorange—not a perfect geometric distance. It also includes your phone’s clock error and small atmospheric delays. GPS solves for that along with your position.

This is trilateration: one satellite places you somewhere on a sphere, two narrow it to a circle, and three narrow it to two possible points.

But your phone’s clock isn’t as precise as the satellites’ atomic clocks. A fourth satellite supplies the extra measurement needed to find your three-dimensional position and correct that clock error.

Tiny timing differences become your position on Earth.
