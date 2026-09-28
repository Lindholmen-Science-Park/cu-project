# CCTV analytics: privacy, retention and predictive-data governance

**Status:** architecture and compliance decision draft — **not legal approval**  
**Last reviewed:** 2026-09-24  
**Scope:** Scandinavium Axis/DataQ → MQTT bridge → AWS → Web Twin, historical analytics and Frölunda SHL/CHL match-day prediction  
**Required approvers before production:** named controller(s), DPO/privacy counsel, arena security/operations owner and information-security owner

This is the project's durable record of why CCTV-data decisions are made. The interactive companion is `cctv-compliance-prediction-plan.canvas.tsx`; this file is the auditable source of truth. Update this document, the DPIA and the processing record whenever the purpose, camera coverage, payload, retention, recipients, model or public output changes.

## 1. Executive decision

The current prototype is **not approved for production public use**:

- `GET /events` is unauthenticated and CORS-readable by any website;
- sampled raw events have a 90-day DynamoDB TTL;
- payloads can contain persistent tracker IDs, precise timestamps, camera-pixel positions and paths, clothing colours, `face`/`Head` attributes and camera serials;
- sampling one record per object per 30 seconds reduces volume but does not anonymise the data.

The production Web Twin shall not read raw events. A private processor shall convert events into sufficiently coarse, small-cell-suppressed zone/time aggregates. Only those aggregates may be exposed through public `now`, `history` and `forecast` APIs.

## 2. Applicable law and authoritative guidance

The governing framework is:

1. EU General Data Protection Regulation, especially Articles 5, 6, 12–14, 15–21, 24–26, 28, 30, 32–35 and 44–49.
2. Sweden's Camera Surveillance Act, **Kamerabevakningslag (2018:1200)**.
3. Sweden's supplementary Data Protection Act, **Lag (2018:218) med kompletterande bestämmelser till EU:s dataskyddsförordning**.
4. IMY guidance for organisational camera surveillance and EDPB Guidelines 3/2019 on video devices.

Sweden removed the permit requirement for camera surveillance on 1 April 2025. This did **not** remove the requirements for a lawful basis, necessity, balancing, transparency, data minimisation, storage limitation, security, accountability or data-subject rights.

Authoritative references, checked 2026-09-24:

- [GDPR official text](https://eur-lex.europa.eu/eli/reg/2016/679/oj)
- [Kamerabevakningslag (2018:1200), current consolidated text](https://www.riksdagen.se/sv/dokument-och-lagar/dokument/svensk-forfattningssamling/kamerabevakningslag-20181200_sfs-2018-1200/)
- [Swedish supplementary Data Protection Act (2018:218)](https://www.riksdagen.se/sv/dokument-och-lagar/dokument/svensk-forfattningssamling/lag-2018218-med-kompletterande-bestammelser_sfs-2018-218/)
- [IMY: rules for organisational camera surveillance from 1 April 2025](https://www.imy.se/verksamhet/kamerabevakning/Regler-for-verksamheters-kamerabevakning/)
- [IMY: eleven-step assessment workflow](https://www.imy.se/verksamhet/kamerabevakning/bedoma-om-kamerabevakning-ar-tillaten/)
- [IMY: determine purpose](https://www.imy.se/verksamhet/kamerabevakning/bedoma-om-kamerabevakning-ar-tillaten/steg-2/)
- [IMY: lawful basis](https://www.imy.se/verksamhet/kamerabevakning/bedoma-om-kamerabevakning-ar-tillaten/steg-3/)
- [IMY: balancing test](https://www.imy.se/verksamhet/kamerabevakning/bedoma-om-kamerabevakning-ar-tillaten/steg-4/)
- [IMY: DPIA assessment](https://www.imy.se/verksamhet/kamerabevakning/bedoma-om-kamerabevakning-ar-tillaten/steg-7/)
- [IMY: transparency and signs](https://www.imy.se/verksamhet/kamerabevakning/bedoma-om-kamerabevakning-ar-tillaten/steg-9/)
- [IMY: protect camera-surveillance personal data](https://www.imy.se/verksamhet/kamerabevakning/bedoma-om-kamerabevakning-ar-tillaten/steg-10/)
- [IMY: data-subject rights in camera surveillance](https://www.imy.se/verksamhet/kamerabevakning/personuppgiftsansvar-och-kamerabevakades-rattigheter/de-registrerades-rattigheter-vid-kamerabevakning/)
- [IMY: employees and camera surveillance](https://www.imy.se/verksamhet/kamerabevakning/personuppgiftsansvar-och-kamerabevakades-rattigheter/kamerabevakning-av-anstallda/)
- [IMY: controller/processor roles](https://www.imy.se/verksamhet/dataskydd/det-har-galler-enligt-gdpr/personuppgiftsansvariga-och-personuppgiftsbitraden/)
- [EDPB Guidelines 3/2019 on processing personal data through video devices](https://www.edpb.europa.eu/sites/default/files/files/file1/edpb_guidelines_201903_video_devices_en_0.pdf)

## 3. Data classification

| Data | Classification for this project | Reason |
|---|---|---|
| Video frames processed by the camera | Personal data if people can be identified | A person can be directly or indirectly identifiable even if the project does not name them. |
| Tracker ID + timestamps + positions/path | Treat as pseudonymous personal data | It singles out and follows one object over time; combining it with time, camera and other information can permit identification. Pseudonymisation is not anonymisation. |
| Clothing colour, `face`, `Head`, bounding box | Personal data / elevated-risk attributes | They increase singling-out and identification risk and are unnecessary for crowd prediction. |
| Camera serial + technical health | Normally operational data | It becomes personal data only if linked to an identifiable operator or individual's behaviour. |
| Numeric MinSPL/MaxSPL/LEQ | Normally non-personal environmental data | This conclusion depends on never transmitting or storing audio, speech, voiceprints or source-level audio features. |
| 15-minute zone count with small-cell suppression | Intended to be anonymous statistical data | It must pass a documented re-identification assessment; merely removing IDs is insufficient. |
| Match schedule, league and opponent | Non-personal event data | Contract and feed-licensing restrictions still apply. |
| Aggregate attendance band | Intended to be anonymous | Do not join it to named tickets, account IDs or individual seat-holder histories. |

The classification is based on actual processing, not on the project's intention. IMY notes that camera surveillance can process personal data even without recording, and privacy-enhancing processing does not automatically make people unidentifiable.

## 4. Purposes and purpose boundaries

Every purpose needs its own necessity analysis, lawful basis, retention and access policy.

### P1 — security camera operation

Examples: preventing, detecting or investigating concrete security incidents. This purpose belongs to the arena's security system and is not automatically the purpose of the research analytics platform.

### P2 — real-time crowd awareness

Anonymous/current zone-level crowd and noise indicators used to inform visitors and arena operations. The exact legitimate interest must be stated, for example reducing crowding and improving safe, accessible movement. “Innovation”, “research” or “better service” alone is too vague.

### P3 — historical service planning and research

Anonymous time/zone aggregates used to understand match-day patterns and evaluate the project. Research does not create a blanket exemption. Purpose limitation, minimisation, safeguards and an appropriate lawful basis remain necessary.

### P4 — match-day prediction and route recommendations

Predict zone demand, queues and numeric sound-pressure bands from anonymous history plus match/context features. The output concerns zones and time windows, not identifiable individuals. It must not be used for employee performance monitoring, behaviour scoring, face recognition, law enforcement or individual profiling.

Changing from P1 to P2–P4 is a material purpose change. The controller must complete a compatibility analysis or establish a new lawful basis before reuse. The Frölunda agreement permits the agreed match use between contracting parties; it is not consent or a GDPR lawful basis from spectators, employees or children.

## 5. Controller, processor and contractual decisions

**Open production blocker:** identify the legal entity or entities that determine why and how P2–P4 are performed.

- If the arena operator and project jointly determine purposes and essential means, document joint controllership and allocate GDPR duties under Article 26.
- If the project/AWS implementation acts only on documented instructions, execute an Article 28 processor agreement and equivalent subprocessor terms.
- Frölunda is not automatically a controller merely because its match data is used. Determine its role from actual decisions and access.
- Record AWS region, services, subprocessors and support-access locations. Complete an EEA/third-country transfer assessment where required.
- **Project input confirmed by the product owner on 2026-09-24:** the agreement with Frölunda permits use of the agreed match data for historical analysis, modelling and predictive Web Twin functionality. Keep the agreement/approval as release evidence. Public SHL/CHL schedule feeds remain third-party sources, so their source terms and attribution requirements are tracked separately from Frölunda's permission.

Required evidence:

- signed Article 26 arrangement or Article 28 data processing agreement;
- subprocessor list and transfer mechanism/assessment;
- Frölunda purpose and data-rights schedule;
- named owner for data-subject requests and incidents.

## 6. Lawful basis and balancing test

For a private arena operator, the likely candidate for P2–P4 is Article 6(1)(f), legitimate interests. This is a proposal, not an approval. The controller must document all three parts:

1. **Purpose test:** the interest is lawful, real, present, specific and explicit.
2. **Necessity test:** demonstrate that each data item and processing step is necessary and that a less intrusive method cannot achieve the purpose equally effectively.
3. **Balancing test:** weigh the interest against reasonable expectations and the rights and freedoms of spectators, children, employees, contractors and passers-by for each camera area and operating period.

Consent is not recommended for arena-wide surveillance because entering a venue does not normally provide a freely given, granular and genuinely optional choice. A contract with Frölunda or a ticket contract is not automatically necessary for processing every person caught by the cameras.

Document at least:

- concrete crowd/safety problem and evidence;
- why door counters, manual counts or anonymous on-device totals alone are insufficient;
- camera fields required for each purpose;
- camera areas, times, children and employee exposure;
- effect of 30-second sampling;
- measures reducing intrusion;
- residual risks and the conclusion for each area/purpose.

## 7. DPIA requirement and change control

The project shall treat a GDPR Article 35 data protection impact assessment as a mandatory production gate. IMY identifies systematic, large-scale monitoring of a publicly accessible place as a paradigm case for a DPIA. Scandinavium monitoring involves a public venue, many people, repeated observations, new analytics and potentially vulnerable groups.

The DPIA must cover the complete chain, not only AWS:

- camera-side image analysis;
- MQTT and Ubuntu forwarder;
- AWS ingestion, raw storage and logs/backups;
- aggregation and anonymity assessment;
- Web Twin publication;
- historical training data and models;
- staff access, vendors, support and incident response;
- rights requests and deletion propagation.

Repeat/review the DPIA before adding a camera, area, attribute, audio capability, longer retention, new recipient, new model target, cross-camera linkage or individual personalisation. If high residual risk remains, consult IMY before processing under Article 36.

## 8. Retention policy

Storage is derived from purpose and necessity; it is not selected merely because DynamoDB supports a TTL. EDPB states that video-device personal data should generally be deleted after a few days and that retention beyond 72 hours requires stronger justification. Tracker metadata is not identical to stored video, but its temporal trajectories create similar surveillance risks; the project therefore adopts the same cautious ceiling pending the DPIA.

| Layer | Target retention | Decision and justification |
|---|---:|---|
| Video/audio in analytics platform | 0 | Not necessary for P2–P4. Process on device only. No speech/audio recording or transmission. |
| Tracker event buffer | Default 24 h; absolute proposed ceiling 72 h | Private troubleshooting/reprocessing only. Automatically delete. A longer period requires a new documented necessity test and DPIA approval. |
| Full paths, colours, face/head attributes, bounding boxes | Do not persist for analytics | Not necessary for zone demand/noise prediction; strip before historical storage. |
| Anonymous 15-minute zone aggregates | 24 months, then reassess or reduce to annual aggregates | Covers multiple SHL/CHL seasons and model validation. Retain only after anonymity assessment and small-cell suppression. If not anonymous, GDPR still applies and the period needs separate justification. |
| Match/context facts | Contract/business requirement | Non-personal data, subject to schedule/feed licensing and contract. |
| Model artefacts and audit metrics | Model lifetime plus documented audit period | Needed for reproducibility, drift and incident analysis; exclude row-level personal data. |
| Security incident hold | Case-specific documented hold | Freeze only the material needed for a concrete incident, restrict access and delete when the hold expires. |

**Current deviation:** the implemented 90-day raw-event TTL is not the approved target. It must be reduced or specifically justified and approved before production. Backups, exports and logs must follow deletion rather than silently extending retention.

## 9. Anonymisation and public-output rules

Removal of names or tracker IDs alone is not anonymisation. Before treating aggregates as outside GDPR, document whether a person can reasonably be singled out, linked or inferred using the output plus other likely available data.

Production rules:

- aggregate by approved physical **zone**, never exact image/world position;
- use 15-minute time buckets for history and prediction;
- start with suppression threshold `k < 5`: suppress, merge with an adjacent zone/time bucket or publish a band instead of an exact count;
- publish bands such as `quiet`, `moderate`, `busy` where exact low counts add little value;
- do not publish raw timestamps, tracker IDs, paths, colours, face/head attributes, bounding boxes or per-camera views that expose small groups;
- avoid differencing attacks: rate-limit, cache consistent bucket values and prevent arbitrary fine-grained query ranges;
- reassess threshold and zones with a motivated-intruder/re-identification test using real venue conditions;
- include freshness, model version/confidence and “counts may overlap” where applicable.

## 10. Target technical architecture

```text
Axis/DataQ
  │ on-device detection; no video/audio to analytics
  ▼
private MQTT → authenticated private ingest
  │ short-lived pseudonymous buffer (24 h default)
  ▼
zone/time aggregator
  │ strip IDs/paths/rare attributes; suppress small cells
  ├── anonymous 15-min history → model training
  ├── GET /venue/now          → public, cached aggregate
  ├── GET /venue/history      → public, fixed buckets
  └── GET /venue/forecast     → public zone/time prediction
```

Security decisions:

- raw `/events` requires service authentication and must not allow wildcard public browser reads;
- least-privilege roles separate ingestion, aggregation, modelling and public serving;
- encrypt in transit and at rest; manage keys and secrets outside the SPA;
- log administrative access and exports, not every public aggregate view containing no personal data;
- no production raw payloads in application logs, analytics tools or error trackers;
- tested automatic deletion and backup expiry;
- documented breach detection, containment, Article 33 assessment and notification workflow.

## 11. Transparency, signs and data-subject rights

IMY recommends two information layers.

### First layer: signs before every monitored entrance

Include at least:

- that camera analytics is operating;
- exact purposes, including crowd-flow analytics/prediction;
- controller identity and contact/DPO details;
- legitimate interest where Article 6(1)(f) is used;
- retention or its criteria;
- a short statement of rights and IMY complaint route;
- link/QR and non-digital location for full information;
- whether sound is captured. If only numeric SPL is measured, state “sound pressure measurement; no speech/audio recording” only after technical verification.

### Second layer: full notice

Provide Articles 13/14 information, recipients, controller arrangement, transfers, detailed retention, rights, prediction logic at a meaningful level, and how to contact the controller. Keep a paper copy available at the venue.

Operational procedures must support access, objection and erasure requests. Responses involving footage or raw events must protect other people, for example by masking. Do not make public disclosure the method for satisfying access rights. Employees have a particularly strong privacy interest; do not use this system to assess performance, breaks or attendance. Consider MBL consultation obligations with employee organisations.

## 12. Historical-data schema

Store one record per approved zone and 15-minute bucket:

```json
{
  "venueId": "scandinavium",
  "zoneId": "entrance-2",
  "bucketStart": "2026-09-24T16:00:00+02:00",
  "sampleCoverage": 0.93,
  "occupancyBand": "moderate",
  "occupancyMean": 42.1,
  "occupancyMax": 57,
  "entries": 84,
  "exits": 11,
  "leqMeanDb": 67.2,
  "leqMaxDb": 74.8,
  "suppressed": false,
  "sourceVersion": 1
}
```

No tracker IDs, raw coordinates or rare person attributes belong in this table. If an exact count fails the suppression rule, set `suppressed: true` and omit the exact metric or replace it with a predefined band.

## 13. Frölunda SHL/CHL prediction design

### Permitted model subject

Predict **zone-level operational conditions**, not a person's behaviour, identity, preferences or likelihood of attending.

### Match record

Maintain one governed AWS event-calendar record per home game. The first iteration uses a reviewed, one-off import from the public SHL and CHL endpoints; it has no CMS or scheduled upstream dependency:

- event ID, SHL/CHL, opponent and season;
- local match date, puck-drop and doors-open time;
- expected/actual attendance **band**, not named ticket holders;
- available entrances, accessibility status, closures and staffing band;
- arena configuration and section capacities;
- licensed/public weather, holiday and transit-disruption context.

The product owner has confirmed that the Frölunda agreement covers the planned historical and predictive match use. Preserve that evidence. Review SHL/CHL feed terms independently before each new seasonal import because source access and schemas are separate third-party concerns.

### Targets and outputs

For each zone and 15-minute interval, predict:

- occupancy and entry/exit flow;
- congestion band;
- queue-time range;
- numeric LEQ range;
- p50 and p90 or another calibrated uncertainty interval;
- data/model confidence and freshness.

### Validation

- split training/validation by complete match, never random rows from the same match;
- report error separately for SHL/CHL, entrance, zone and match phase;
- compare against simple baselines such as median of similar matches;
- document missing cameras, sampling coverage and operational changes;
- monitor drift and require review before retraining or promoting a model;
- keep a model card containing version, features, excluded fields, training range, metrics, known limitations, owner and approval date.

### Web Twin recommendation

For a seat/section selected by the user, evaluate feasible entrance–arrival–route combinations using:

```text
score = walking time
      + predicted queue time
      + congestion penalty
      + accessibility constraint/penalty
      + operational closure constraint
```

The seat may remain in browser state; the forecast service only needs a destination zone/section, not identity or ticket-holder data. Return two or three alternatives with estimated ranges, confidence and a reason. Never present the prediction as an evacuation or emergency route. Live operations must be able to close an entrance and override recommendations immediately.

Example output:

> For Section B at today's CHL match, Entrance 2 is forecast to be least busy at 18:05–18:20. Estimated queue 4–7 minutes; accessible indoor route about 6 minutes. Confidence: medium.

## 14. Decision register

| ID | Decision | Status | Reason/evidence | Verification |
|---|---|---|---|---|
| D-001 | Treat raw tracker events as pseudonymous personal data | Mandatory design assumption | Singling-out plus time/location linkage; GDPR definition and IMY camera guidance | DPIA and data inventory approve classification |
| D-002 | No public raw `/events` in production | Production blocker | Confidentiality, minimisation, purpose limitation and KBL confidentiality risk | Anonymous external test cannot retrieve raw events |
| D-003 | No video/audio ingestion for P2–P4 | Mandatory | Not necessary; audio substantially increases privacy intrusion | Packet/schema test and vendor configuration review |
| D-004 | Keep only numeric SPL summaries | Proposed, verify technically | Needed for noise forecasting without speech content | Confirm camera emits no audio or voice-derived data |
| D-005 | Raw buffer 24 h default, 72 h proposed ceiling | Pending DPIA/legal approval | Troubleshooting need balanced against EDPB storage guidance | Automated TTL and deletion test |
| D-006 | Strip paths, colours, face/head and bounding boxes before history | Mandatory | Not necessary for zone prediction | Schema allow-list test |
| D-007 | Historical bucket = zone × 15 minutes | Proposed | Useful match-arrival resolution with lower re-identification risk | Product evaluation + anonymisation test |
| D-008 | Suppress/merge cells below initial `k=5` | Proposed minimum | Reduces singling-out and differencing risk | Motivated-intruder test; DPO approval |
| D-009 | Retain anonymous aggregates for 24 months | Pending proof of anonymity and necessity | Multiple seasons required for SHL/CHL validation | Annual review and deletion job |
| D-010 | Treat DPIA as mandatory | Mandatory production gate | Systematic large-scale monitoring of publicly accessible venue | Signed DPIA; Article 36 decision recorded |
| D-011 | Article 6(1)(f) is candidate basis for private controller | Pending controller/legal decision | Likely legitimate-interest context; not established by Frölunda contract | Signed three-part LIA per purpose/area |
| D-012 | Predictions concern zones/time, never identifiable people | Mandatory | Avoid unnecessary profiling and individual automated decisions | Feature/output schema review |
| D-013 | Model training uses complete-match holdouts | Mandatory model-quality rule | Prevents temporal leakage and overstated performance | Reproducible evaluation report |
| D-014 | Predictions show ranges, confidence and freshness | Mandatory UX rule | Avoid false precision and unsafe reliance | UI acceptance tests |
| D-015 | Prediction is not emergency routing | Mandatory safety rule | Model uncertainty and unavailable real-time hazard information | Copy, API and operations runbook review |
| D-016 | Frölunda permission covers agreed historical and predictive match use | Confirmed project input; evidence required for release | Product owner confirmation 2026-09-24; third-party feed terms and GDPR roles remain separate | Attach agreement/contract-owner evidence to release record |
| D-017 | 2026–27 SHL/CHL calendar is imported once into AWS; no CMS or scheduled feed | Implemented architecture decision | Source APIs and identifiers are seasonal; runtime must remain stable when they change | Dry-run review, import receipt and `GET /calendar` acceptance test |
| D-018 | First prediction iteration contains no ML | Approved for iteration 1 | Establish governed calendar and aggregate history before model claims | No model endpoint/UI claim until baseline rules and validation data are approved |
| D-019 | Live observations and forecasts use separate API/UI states | Mandatory | Prevent live measurements from being represented as predictions | `/events` never populates forecast fields; UI mode and copy remain distinct |
| D-020 | Venue Map live sensor areas use provisional display bands | Prototype-only | Crowd display is camera count scaled 0–12, not people/m²; sound display is LEQ scaled 45–85 dB. Low/medium/high boundaries are visual aids pending camera coverage calibration. | UI labels the values as live estimates, notes overlap, and never calls them forecasts |
| D-021 | Camera heat areas are influence approximations, not visibility boundaries | Prototype-only | USDA provides camera position and yaw but no calibrated field-of-view polygon or wall geometry. A reproducible visual mask is extracted from the Venue Map's light-grey corridor pixels, but it is not authoritative building geometry. | Clip heat areas to the derived corridor mask and keep structural map graphics above them; add reviewed per-camera coverage polygons and authoritative wall geometry before treating areas as actual visibility |

Statuses must not be changed to “approved” without naming approver, date and evidence link.

## 15. Required compliance evidence

Before production, the release record must link to:

- data-flow and system diagrams including camera-side processing;
- data inventory and Records of Processing Activities entry;
- purpose specification and signed lawful-basis/LIA assessment;
- signed DPIA and residual-risk decision;
- controller/joint-controller/processor contracts and subprocessors;
- Frölunda and schedule/feed data-rights approval;
- camera/zone register and current payload schema;
- retention/deletion configuration and test evidence, including backups;
- anonymisation and small-cell re-identification test;
- security threat model, access review and incident runbook;
- first- and second-layer notices and placement evidence;
- data-subject request procedure and owner;
- model card, validation report, safety limitations and operations override runbook;
- release approval from the DPO/privacy counsel and named business owner.

## 16. Delivery sequence

1. **Stop exposure:** protect raw `/events`; remove browser dependency on raw fields.
2. **Governance:** assign roles; finish LIA, DPIA, contracts, processing record and notices.
3. **Anonymous history:** create zones, allow-listed aggregator, suppression and deletion tests.
4. **Public APIs:** `/venue/now` and `/venue/history` using fixed anonymous buckets.
5. **Match calendar:** reviewed one-off SHL/CHL import into the governed AWS calendar; re-review each season.
6. **Offline prediction pilot:** match-level validation, model card and safety review.
7. **Web Twin guidance:** arrival/entrance alternatives with uncertainty and live override.
8. **Controlled production:** match-day pilot, monitoring, rights workflow and periodic DPIA review.

## 17. Open decisions

- Which legal entity is controller for P2–P4?
- Does the existing camera notice and original purpose cover analytics, or is a new purpose/basis required?
- Are any raw frames recorded elsewhere, and what is that separate retention?
- Does the sound topic contain only SPL numbers at every stage?
- What are the physical camera-to-zone mappings and overlap areas?
- What threshold and zone size pass the real re-identification test?
- What attribution or other conditions do the SHL and CHL public-feed terms require for the one-off import and Web Twin display?
- Which aggregate attendance and operational fields may Frölunda provide?
- Who owns live entrance closures and recommendation overrides?
- What forecast-error threshold is acceptable before the UI must fall back to static guidance?

No open item above may be silently resolved in code. Record the decision here, update the DPIA where applicable and attach the approval evidence.
