# Verification checklist — office internet demo

Complete in order. Tick mentally or copy to a notepad for the demo day.

## A. LAN path (proves Kit + viewer)

- [ ] Kit running (`startstream_prod.bat` or `startstream.bat`)
- [ ] Local browser: Vite/dev or `http://<lan-ip>:…` shows CU and video
- [ ] Workstation firewall demo rules applied (`firewall/open-demo-ports.ps1`) **or** equivalent

## B. DNS + HTTPS UI

- [ ] `nslookup oulu.youniteai.com 8.8.8.8` → `80.75.102.162`
- [ ] Phone/laptop: `https://oulu.youniteai.com/` loads the built viewer (TLS OK)
- [ ] Optional basic auth works

## C. Signaling (WSS)

- [ ] Browser DevTools → Network: WebSocket to `wss://oulu.youniteai.com/signaling/...` reaches Kit (not 502/404)
- [ ] Kit log shows a stream client connecting

## D. Media on mobile data (required)

- [ ] Phone on **cellular** (Wi‑Fi off): open the same HTTPS URL
- [ ] Video + audio appear within ~30s
- [ ] If signaling OK but black video: confirm UDP DNAT `49100–49200`, then add STUN/TURN per `kit/ice-servers.demo.overlay.md` and retest

## E. Tear-down

- [ ] Quit Kit
- [ ] `firewall/close-demo-ports.ps1`
- [ ] Close office UDP DNAT / disable HAProxy kit backend
- [ ] Revert any temporary `webrtc.iceServers` kit edits
