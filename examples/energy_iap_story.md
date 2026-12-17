# Energy system and in-app energy purchase

As a player of a mobile puzzle game
I want my energy to refill over time and to be able to buy energy packs
So that I can keep playing without long interruptions

## Acceptance Criteria
- Starting a level costs 1 energy; a level cannot be started with 0 energy
- Energy refills by 1 point every 20 minutes up to a maximum of 5
- Refill continues while the app is closed, based on server time
- Buying the "Energy Pack" in-app product adds 10 energy, which may exceed the maximum
- Energy is granted only after the store purchase is verified by the server
- A purchase that fails or is cancelled in the store grants no energy and shows a message
