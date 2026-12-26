# The window of ATSB VSC

The app with the window and the menu bar icon. It shows and sets what the service of [ATSB AoIP for the Mac](../README.md) does, over the socket of section 2 of
[interfaces.md](../interfaces.md), and does nothing else: no audio, no network. Closing the window keeps the icon; quitting the app leaves the service and the audio running. Only one copy runs: a second one brings the first to the front and ends.

Swift 6 and SwiftUI, macOS 14 and later, no packages of others, no Xcode project.

## Build and start

    make                                        build/ATSB VSC.app, for Apple and Intel processors, signed ad hoc
    make SIGN="Developer ID Application: ..."   signed for distribution, with the hardened runtime
    make test                                   unit tests, and the self-check of the fake service
    make run                                    start it against the service of this Mac
    make run CONTROL=/path/to/socket            start it against another socket

`--control PATH` after the app's name chooses the socket, as with the service.

## Without the service

    python3 tests/fake_service.py /path/to/socket --out 32 --in 4 &
    make run CONTROL=/path/to/socket

The fake service speaks the contract with moving levels and obeys orders; `--out` and `--in` take any number from 1 to 64. Its options choose states and faults:
`--faults one-network` (some channels over one network), `--faults all` (every state an input can have), `--clock none`, `--driver away`, `--b none`,
`--b no-address`, `--lead auto`, `--usb a` (or `b`, `both`: which networks are USB adapters), `--off`, `--no-transmit`, `--refuse`, `--bad`, `--count`; `--log` prints every order that arrives. `--help` lists them all.

## Where things are

| Path | Owner of |
|---|---|
| `src/Control/` | the contract: the state line, the orders, the connection, and what counts as a fault. No user interface; this is what the unit tests cover |
| `src/App/ServiceModel.swift` | what the window knows, and when it talks to the service |
| `src/App/Visibility.swift` | whether anybody can see the window or a menu |
| `src/App/MeterBank.swift`, `MeterLevels.swift` | the meters, their scale and their levels |
| `src/App/ChannelList.swift`, `ChannelColumn.swift`, `ScrollWindow.swift` | the list of channels of one direction: roomy up to 4, compact from 5, scrolling under a fixed scale above 16 |
| `src/App/ChannelsField.swift` | how many channels the device receives and sends |
| `src/App/ChoiceBar.swift`, `MenuField.swift`, `SquareButtonStyle.swift`, `InfoButton.swift`, `Labeled.swift` | the shared controls. Every choice in the window is one of them |
| `src/App/Theme.swift` | all measures, fonts and colours |
| `src/App/*Card.swift` | one section of the window each |
| `src/App/NetworkMenu.swift` | the menu Network: what is set once and seldom again |
| `src/Info.json` | the Info.plist of the app, converted when it is built |
| `tests/` | unit tests and the fake service |

## How it stays light

- While the window is seen or a menu is open, the app stays connected and gets ten states a second. Otherwise it lets go of the socket and looks once every 5 seconds,
  for the menu bar icon. A covered or minimised window counts as not seen.
- The app has no timer for drawing. It waits in the kernel for the next line of the service.
- Levels, Mbit/s and everything else are kept apart, so ten new levels a second redraw the two meter drawings and nothing else. Figures of the meters are renewed
  every third line, Mbit/s once a second.
- A list of more than 16 channels scrolls, and of its meters only the rows that are seen are drawn anew. The counters are kept apart from the rest too: they run
  exactly when things are bad, and the lists need not be laid out for them.
- An order given while nobody looks (the menu of the menu bar icon) opens a connection for itself, waits for the answer and lets go.
- Measured on an Apple M-series Mac with the fake service, 16 x 16, all meters moving, window in front: about 3 % of one core. Window hidden: below what `ps` can
  show (under 0.05 %). Not measured again with 64 x 64.

## What was tested

| | |
|---|---|
| Reading the state (the example is read out of interfaces.md), the orders, lines cut by the socket, faults of the device and of single channels, the summary line, when to ask before an interruption | Software, `make test` |
| The model against the fake service: an order while nobody looks, a refusal, letting go of the socket, also with a service of another version | Software, `make test` |
| 4 x 4, 16 x 16, 64 x 64, 4 in with 32 out, channels over one network, light and dark, drawn without showing a window | Software, looked at in pictures |
| Scrolling a long list, the Custom popover, the menus | Pending |
| Window against the fake service: 2 x 2, 4 x 4, 16 x 16, light and dark, network B missing, no clock, driver away, service away, a direction off, the question before a change of rate | Software, looked at in pictures |
| Orders sent by clicking: source of all outputs and of one, rate with its question, Transmit off | Software, against the fake service |
| Window against the real service with no network chosen | Software |
| With the driver, with real networks | Pending |

Copyright (c) 2026 Rieger Gergő and the ATSB contributors
