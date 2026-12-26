# Web page of the SD16

> [!IMPORTANT]
> In the released images of 1.3.0 and 1.4.0. What was tried on a real SD16, and with which version: [validation](validation.md).

The SD16 takes an IP address on the port in use, next to SoundGrid, and serves a web page: meters, state, event log, and the controls of the
stagebox. Any browser of the same network will do, on a phone or a tablet too. Programs use the [HTTP interface](http-api.md).

![The page while LV1 controls the unit](../../../../docs/images/sd16-web-page.png)

> [!WARNING]
> **There is no login. Whoever reaches the SD16 over the network can control it, 48 V included.** Keep guests and public Wi-Fi out of
> that network.

## Open it

1. Connect port A to the network as usual. SoundGrid itself needs no address. When the SD16 has changed over to port B, its
   [backup](user-guide.md#port-b-the-backup-of-port-a), the page is there under the same address.
2. Find the address. The surest way is the **fixed address**: turn the OUT switch to **9-16**, wait 10 s, and open `http://192.168.10.100`. Your computer needs
   an address that begins with the same three numbers and ends with another one, with the netmask `255.255.255.0`. There is no router and no DHCP there. Only one box in a network
   may stand on 9-16 ([why](user-guide.md#operating-modes)). When another device already has the address, the SD16 leaves it alone and takes one of its own choice, as below without a server.
   On 1-8 and 17-24 the address comes from the network:
   - **With a DHCP server** (most routers): look in the list of its clients for the name `SD16`.
   - **Without one**: after about 12 s the SD16 takes an address of its own, `169.254.x.y`, where `x` and `y` are the last two
     bytes of its Ethernet address in decimal (0 and 255 become 1 and 254 for `x`).
     Nobody can read these bytes on the unit: a capture of the network shows them, and the address itself, which the SD16 announces with ARP when it takes it. The
     computer or phone must have an address of this kind too, which it takes by itself when no server answers. If another
     device already has the address, the SD16 takes a different one.
3. Type `http://` and the address into the browser, **in digits**. A name that the router gives to the SD16 is refused with error 403: see
   [other web sites](#other-web-sites). There is no encryption.

The SD16 answers `ping`. On 1-8 and 17-24 it goes on looking for a DHCP server; the address changes when one answers. The page says under "Given by" where the address
comes from: DHCP, fixed, or the SD16 itself.

### Set the address on the page

Below the status block: choose *Fixed IP*, type address and netmask, and press *Apply*; or *IP by DHCP*. Possible in every position of the OUT switch. Audio, SoundGrid,
gain and 48 V go on untouched.

- The SD16 first asks the network whether another device has the address. If so, nothing changes, and the page says so.
- Else it changes over after about 4 s. The page cannot follow by itself: it shows the new address as a link. **Open it within 60 s, or the SD16 goes back** to the
  address before, so a typing error locks nobody out. Your computer needs an address in the new network too.
- *IP by DHCP* has no way back after 60 s: look for `SD16` in the list of your router.
- **Until power-off.** Nothing is stored. Turning the OUT switch also ends it: then the address is what the position says, and 9-16 always gives 192.168.10.100.
- Refused: addresses that no single device can have, such as `0.…`, `127.…`, `224.…` and above, the first and the last one of the network, and netmasks with gaps, shorter than
  `255.0.0.0` or longer than `255.255.255.252`. A router cannot be set: the SD16 answers whoever asks, also from another network.

## Controls

Choose a channel, then use the controls for it.

| Control | What it does |
|---|---|
| Gain | 1 or 5 dB up or down, -3 to 60 dB |
| Line | gain 0 dB, what LV1 calls line mode |
| 48 V on | **hold the button for 2 s**, with a finger or the mouse, or with Space or Enter when the button has the focus. Letting go, sliding off or any other key cancels it, and so does a lost connection. A key and the mouse together do nothing. The input is silent for 1 s |
| 48 V off | one tap, or Space or Enter, at once |
| +18 / +24 dBu | full scale of outputs 1 to 8. The digital outputs 9 to 12 stay at 0 dB |
| Identify | the LEDs of the ports blink for 10 s |
| Clear | empties the event log, the peaks and the error counts of the page. LV1 keeps its own |

"48 V" means that the SD16 commands it. It cannot measure the voltage.

**In safe mode** (OUT on 17-24) gain and 48 V are locked by the hardware. The page says so and switches these controls off.

**Nothing is kept at power-off.** The SD16 starts with 0 dB and 48 V off, until LV1 or the page says something else.

## Together with LV1

LV1 does not learn of a change on the page: it goes on showing its own value, and its next step starts from there (seen on the unit). So
**while LV1 uses the SD16, gain and 48 V are controlled by LV1 alone**. The page says "Controlled by LV1", switches these keys off, and the
[HTTP interface](http-api.md) refuses such a request too. If LV1 connects while you hold the 48 V key, 48 V does not come on.

- **With the OUT switch on 9-16**, the position for setting up, the page may set gain and 48 V also while LV1 is there. It says "LV1 does not follow": the
  last command wins, a gain can jump at the next step in LV1, and 48 V can be on while LV1 shows it off. Turn the switch back to 1-8 before the show.
- **48 V off stays possible**, at once. LV1 will not show it: there the button still says on.
- The output level, identify and clear stay possible as well. LV1 does not follow the output level either.
- **LV1 uses the SD16** from the moment when it claims it until it releases it, or while it works with it without a claim: that is so when another
  computer takes the place of the one that had claimed it, or when several LV1 systems share the SD16. An LV1 that only lists the SD16 does not
  count. When LV1 crashes or its cable is out, the page is free again
  10 s after the last sign of life. When LV1 is back, the keys are off again; gain and 48 V stay as they are until LV1 sends something.
  What was changed meanwhile, LV1 does not know: the page shows LV1's own value next to the channel.
- Not known: whether every LV1 that works without a claim keeps asking for the state of the clock, by which the SD16 notices it; next to one that
  does not, the page stays free and the last command wins.
- When one of two LV1 systems releases the SD16 while the other one works with it, the page can be free for a moment, mostly less than half a second.
- The page is also locked while ATSB Flasher shows the live values and an LV1 on the same computer lists the SD16, although nobody works with it: together they look
  like one LV1 at work. It is free 10 s after one of them is closed.
- Loading a session or assigning the stagebox in LV1 most likely sends all its values again (Inferred, not tested).

## What it shows

Meters are peaks in dB below full scale, new about 4 times a second. The highest one since the page was opened stays marked. All open pages
show the same, and reading them takes nothing away from the meters and error counts of LV1.

- **Reserve**: how long before it was needed the audio from the network arrived, in ms, now and the least since the last *Clear*. Near 0,
  the next hiccup of the network will be heard: raise the network buffer in LV1.
- **Lost or late**: audio packets missing, damaged or too late to be played. Counted only while LV1 asks for them.
- **Source silent**: the longest time that an output which was playing got exact digital silence, in packets that all arrived. The computer that
  made the sound had stopped for a moment; the network and the SD16 did not lose anything. An open microphone or any noise in the mix
  hides it. A hard gate or a sampler can look the same.
- **Events**: the last 24, the newest first, with the time of the computer that shows the page. Events of one kind that follow each other within
  2 to 3 s are one line with a count. The list is gone when the SD16 is switched off.
- Clock, converters, receive phase and ADC link are for diagnosis: see the
  [hardware checklist](hardware-checklist.md#image-start-up-and-audio).

When the SD16 stops answering, the page says so, dims what it showed last and switches its controls off.

One browser is served at a time. Several open pages share it and are updated less often. The SD16 does not answer in the last 10 ms before a new
configuration from LV1 starts, and until it has started. Browsers from about 2020 on will do.

## Other web sites

A web site that somebody on this network has open cannot change or read anything in the SD16:

- A change needs a `PUT` or `PATCH` request. A browser asks first whether another site may send one, and the SD16 says no.
- A site can make its own name point to the address of the SD16 (DNS rebinding). The SD16 answers only when it is asked for by an address in
  digits, which such a site cannot use.
- The page cannot be shown inside another one.

This protects against web sites and accidents, not against people on the same network.

<!-- Copyright (c) 2026 Rieger Gergő and the OpenStagebox contributors -->
