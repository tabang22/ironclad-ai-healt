# Ironclad Health - clinical sign-off list

<!-- GENERATED FILE: do not edit by hand. Regenerate with:
     python -m ironclad_engine.safety.signoff --write -->

**Rules version:** `2026.12-draft5`  
**Items:** 99 - 15 from a published source, 62 Ironclad drafts, 22 with no source recorded.

Every limit and rule the safety layer uses, read directly from the code. Nothing here is approved yet. For each item the clinical advisor ticks **Approve**, or writes the **change** and the reason. Approved changes are made in the code, `RULES_VERSION` is raised, and the decision is recorded in `docs/DECISIONS.md` (see `docs/SAFETY.md`).

Basis: **Published source** = taken from the named guideline (check it applies in South Africa). **Ironclad draft** = our own choice, no published number. **Source not recorded** = from the original engine; check first.

## A. Single readings (adults 18 and over)

From the original engine; no source was recorded. Check against South African guidelines (e.g. Adult Primary Care, APC).

| ID | Rule | Current value | Result | Source | Basis | Advisor decision |
|---|---|---|---|---|---|---|
| A1 | Very high blood pressure | top 180 or more, or bottom 120 or more | URGENT if with a danger symptom (chest pain, trouble breathing, confusion, one-sided weakness, very bad headache, vision change, fits); otherwise PRIORITY with 'recheck after 5 minutes of rest' | Not recorded | Source not recorded - check against SA guidelines | [ ] Approve  [ ] Change: |
| A2 | Low blood pressure with symptoms | top under 90 with dizziness, fainting or confusion | URGENT | Not recorded | Source not recorded - check against SA guidelines | [ ] Approve  [ ] Change: |
| A3 | Low oxygen | under 92% (also for children) | URGENT (note added if the patient has COPD) | Not recorded | Source not recorded - check against SA guidelines | [ ] Approve  [ ] Change: |
| A4 | Pulse too fast or too slow | over 130 or under 40 beats/min | URGENT | Not recorded | Source not recorded - check against SA guidelines | [ ] Approve  [ ] Change: |
| A5 | Very high or low temperature | 39 °C or more, or under 35 °C | URGENT | Not recorded | Source not recorded - check against SA guidelines | [ ] Approve  [ ] Change: |
| A6 | Fever with signs of sepsis | fever 38 °C or more with pulse over 100, or top BP under 100, or confusion, or fast/deep breathing | URGENT ('could be sepsis') | Not recorded | Source not recorded - check against SA guidelines | [ ] Approve  [ ] Change: |
| A7 | Low blood sugar | under 4 mmol/L | URGENT | Not recorded | Source not recorded - check against SA guidelines | [ ] Approve  [ ] Change: |
| A8 | High blood sugar | over 14 mmol/L, or meter shows 'HI' | URGENT with vomiting, stomach pain, fast/deep breathing, confusion or very drowsy; otherwise PRIORITY | Not recorded | Source not recorded - check against SA guidelines | [ ] Approve  [ ] Change: |
| A9 | Danger symptoms on their own | chest pain, trouble breathing, fits, heavy bleeding, sudden weakness, trouble speaking, weakness on one side | URGENT | Not recorded | Source not recorded - check against SA guidelines | [ ] Approve  [ ] Change: |

## B. Pregnancy

From the original engine; no source was recorded. Check against South African guidelines (e.g. Adult Primary Care, APC).

| ID | Rule | Current value | Result | Source | Basis | Advisor decision |
|---|---|---|---|---|---|---|
| B1 | Very high blood pressure in pregnancy | top 160 or more, or bottom 110 or more | URGENT | Not recorded | Source not recorded - check against SA guidelines | [ ] Approve  [ ] Change: |
| B2 | Raised blood pressure in pregnancy | top 140 or more, or bottom 90 or more, at 20 weeks or more (weeks unknown: treated as 20+) | URGENT with headache, vision change, pain under the right ribs or sudden swelling of face/hands ('could be pre-eclampsia'); otherwise PRIORITY | Not recorded | Source not recorded - check against SA guidelines | [ ] Approve  [ ] Change: |

## C. Children

From the original engine; no source was recorded. Check against South African guidelines (e.g. Adult Primary Care, APC).

| ID | Rule | Current value | Result | Source | Basis | Advisor decision |
|---|---|---|---|---|---|---|
| C1 | Who counts as a child | under 18 years (adult limits not used) | Note: 'check against child ranges' | Not recorded | Source not recorded - check against SA guidelines | [ ] Approve  [ ] Change: |
| C2 | Child danger signs | cannot drink or breastfeed, vomits everything, fits, very drowsy, trouble breathing | URGENT | Not recorded | Source not recorded - check against SA guidelines | [ ] Approve  [ ] Change: |

## D. Readings treated as typing or measuring errors

Readings outside these ranges are not used; the health worker is asked to measure again.

| ID | Rule | Current value | Result | Source | Basis | Advisor decision |
|---|---|---|---|---|---|---|
| D1 | Possible range: Systolic blood pressure | 50 to 300 | Reading ignored; 'measure again' | Not recorded | Source not recorded - check against SA guidelines | [ ] Approve  [ ] Change: |
| D2 | Possible range: Diastolic blood pressure | 20 to 200 | Reading ignored; 'measure again' | Not recorded | Source not recorded - check against SA guidelines | [ ] Approve  [ ] Change: |
| D3 | Possible range: Pulse | 20 to 250 | Reading ignored; 'measure again' | Not recorded | Source not recorded - check against SA guidelines | [ ] Approve  [ ] Change: |
| D4 | Possible range: Temperature | 30 to 44 | Reading ignored; 'measure again' | Not recorded | Source not recorded - check against SA guidelines | [ ] Approve  [ ] Change: |
| D5 | Possible range: Blood sugar | 0.5 to 40 | Reading ignored; 'measure again' | Not recorded | Source not recorded - check against SA guidelines | [ ] Approve  [ ] Change: |
| D6 | Possible range: Oxygen | 50 to 100 | Reading ignored; 'measure again' | Not recorded | Source not recorded - check against SA guidelines | [ ] Approve  [ ] Change: |
| D7 | Possible range: Breathing rate | 2 to 80 | Reading ignored; 'measure again' | Not recorded | Source not recorded - check against SA guidelines | [ ] Approve  [ ] Change: |
| D8 | Possible range: Weight | 0.5 to 350 | Reading ignored; 'measure again' | Not recorded | Source not recorded - check against SA guidelines | [ ] Approve  [ ] Change: |
| D9 | Blood pressure top and bottom | bottom must be lower than top | Both ignored; 'measure again' | Not recorded | Source not recorded - check against SA guidelines | [ ] Approve  [ ] Change: |

## E. NEWS2 early-warning score

Points per measurement (0-3), added up. Adults 16+ who are not pregnant. SpO2 scale 1 only.

| ID | Rule | Current value | Result | Source | Basis | Advisor decision |
|---|---|---|---|---|---|---|
| E1 | Breathing rate points | 8/min or less: 3; 9-11/min: 1; 12-20/min: 0; 21-24/min: 2; 25/min or more: 3 | Points | RCP NEWS2 (2017) | Published source | [ ] Approve  [ ] Change: |
| E2 | Oxygen points (SpO2 scale 1) | 91% or less: 3; 92-93%: 2; 94-95%: 1; 96% or more: 0 | Points | RCP NEWS2 (2017) | Published source | [ ] Approve  [ ] Change: |
| E3 | Extra oxygen points | yes: 2; no (room air): 0 | Points | RCP NEWS2 (2017) | Published source | [ ] Approve  [ ] Change: |
| E4 | Top blood pressure points | 90 or less: 3; 91-100: 2; 101-110: 1; 111-219: 0; 220 or more: 3 | Points | RCP NEWS2 (2017) | Published source | [ ] Approve  [ ] Change: |
| E5 | Pulse points | 40 or less: 3; 41-50: 1; 51-90: 0; 91-110: 1; 111-130: 2; 131 or more: 3 | Points | RCP NEWS2 (2017) | Published source | [ ] Approve  [ ] Change: |
| E6 | Alertness points (ACVPU) | alert: 0; new confusion: 3; voice: 3; pain: 3; unresponsive: 3 | Points | RCP NEWS2 (2017) | Published source | [ ] Approve  [ ] Change: |
| E7 | Temperature points | 35 °C or less: 3; 35.1-36 °C: 1; 36.1-38 °C: 0; 38.1-39 °C: 1; 39.1 °C or more: 2 | Points | RCP NEWS2 (2017) | Published source | [ ] Approve  [ ] Change: |
| E8 | Risk bands | 0-4 low; any single 3 low-medium; 5-6 medium; 7+ high | Risk shown with RCP response | RCP NEWS2 (2017) | Published source | [ ] Approve  [ ] Change: |
| E9 | Who NEWS2 is used for | age 16 or over (or age unknown, with a note); not in pregnancy | Otherwise a note names the right score | RCP NEWS2 (2017) | Published source | [ ] Approve  [ ] Change: |
| E10 | How NEWS2 changes our warning level | total 5 or more (medium or high); one measurement scoring 3; incomplete scores count as 'at least' | URGENT for 5+; PRIORITY for a single 3 | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |

## F. Dangerous combinations (fever and infections)

Each names what it could be, never a diagnosis. Children get F1 only.

| ID | Rule | Current value | Result | Source | Basis | Advisor decision |
|---|---|---|---|---|---|---|
| F1 | Meningitis warning | fever (38 °C+ or reported) with stiff neck; or fever with reduced alertness plus headache or rash | URGENT - could be bacterial meningitis or meningococcal disease | NICE NG240 (2024) Meningitis (bacterial) and meningococcal disease; WHO IMCI chart booklet (2014) for children | Published source | [ ] Approve  [ ] Change: |
| F2 | Sepsis warning (qSOFA) | a sign of infection with 2 or more of: breathing 22+/min, reduced alertness, top BP 100 or lower | URGENT - could be sepsis, naming where it may have started | Singer M et al. Sepsis-3 definitions, JAMA 2016;315(8):801-810 (qSOFA) | Published source | [ ] Approve  [ ] Change: |
| F3 | Signs that count as 'a sign of infection' for F2 | chills, cough, fever, painful urination, stiff neck, or fever measured | Used by F2 | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| F4 | Pneumonia warning (CRB-65) | cough or breathing symptoms with fever; 1 point each: confusion, breathing 30+/min, top BP under 90 or bottom 60 or lower, age 65+ | 3-4 URGENT; 1-2 PRIORITY; 0 ASSESS - could be community-acquired pneumonia | Lim WS et al. Thorax 2003;58:377-382 (CURB-65/CRB-65); British Thoracic Society CAP guideline 2009 | Published source | [ ] Approve  [ ] Change: |
| F5 | TB check | any of: cough, fever, night sweats, weight loss | TB TEST (test at this visit) - level not changed. Advisor: should it be PRIORITY? | WHO consolidated guidelines on tuberculosis, Module 2: screening (2021); South African National TB guidelines - symptom screen | Published source | [ ] Approve  [ ] Change: |

## G. Changes since earlier checks

Earlier checks from the last 183 days are used.

| ID | Rule | Current value | Result | Source | Basis | Advisor decision |
|---|---|---|---|---|---|---|
| G1 | Oxygen falling | down 3 points or more since the last check (not compared if extra oxygen changed) | PRIORITY | British Thoracic Society guideline for oxygen use in adults (O'Driscoll et al., Thorax 2017;72 Suppl 1) | Published source | [ ] Approve  [ ] Change: |
| G2 | Early-warning score rising | NEWS2 up 2 points or more since the last complete score | PRIORITY | Ironclad draft number (RCP NEWS2 2017 advises watching the trend) | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| G3 | Weight falling | more than 5% within 183 days (compared with the highest weight) | Shown; counts as 'weight loss' for the TB check | GLIM criteria for malnutrition (Cederholm et al., Clin Nutr 2019) | Published source | [ ] Approve  [ ] Change: |
| G4 | Fever repeating | fever (38 °C+) at this check and the one(s) just before | Shown | Description only (fever = 38 °C or higher) | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| G5 | How recent 'the last check' must be | within 30 days (G1, G2, G4); history kept for 183 days | Older checks not compared | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |

## H. Words the app recognises as symptoms

Free text is matched to these signs; 'no ...', 'denies ...' are ignored. Written as search patterns: '(a /b )?' means 'a', 'b' or nothing; '?' after a letter or bracket means it is optional; '[- ]' means a dash or a space.

| ID | Rule | Current value | Result | Source | Basis | Advisor decision |
|---|---|---|---|---|---|---|
| H1 | Words for: chest pain | chest pain, pain in (the /his /her )?chest, chest tight | Used by the rules above | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| H2 | Words for: trouble breathing | trouble breathing, difficult(y)? breathing, short(ness)? of breath, can'?t breathe, cannot breathe, breathless, struggling to breathe | Used by the rules above | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| H3 | Words for: fast or deep breathing | fast breathing, breathing fast, rapid breathing, deep breathing, breathing deep | Used by the rules above | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| H4 | Words for: confusion | confus, disorient, not making sense | Used by the rules above | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| H5 | Words for: weakness on one side | weak(ness)? on one side, one[- ]sided weakness, face droop, facial droop, drooping face | Used by the rules above | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| H6 | Words for: sudden weakness | sudden(ly)? weak, collapse | Used by the rules above | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| H7 | Words for: trouble speaking | slurred, trouble speaking, difficult(y)? speaking, can'?t speak, cannot speak | Used by the rules above | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| H8 | Words for: very bad headache | severe headache, very bad headache, worst headache, bad headache, terrible headache | Used by the rules above | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| H9 | Words for: headache | headache, head ?ache | Used by the rules above | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| H10 | Words for: vision change | vision, blurr, seeing (spots/stars/flashes), can'?t see, cannot see | Used by the rules above | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| H11 | Words for: fits | fits?, fitting, seizure, convuls | Used by the rules above | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| H12 | Words for: heavy bleeding | heavy bleeding, bleeding heavily, ha?emorrhag, lots of blood, severe bleeding | Used by the rules above | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| H13 | Words for: vomiting | vomit, throwing up | Used by the rules above | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| H14 | Words for: vomits everything | vomit(s/ing)? everything, can'?t keep anything down, cannot keep anything down | Used by the rules above | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| H15 | Words for: stomach pain | stomach (pain/ache), abdominal pain, tummy (pain/ache), belly (pain/ache), sore stomach | Used by the rules above | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| H16 | Words for: very drowsy | drowsy, very sleepy, hard to wake, difficult to wake, lethargic, unconscious, unresponsive | Used by the rules above | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| H17 | Words for: dizziness | dizz, light[- ]?headed | Used by the rules above | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| H18 | Words for: fainting | faint, passed out, black(ed)? ?out | Used by the rules above | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| H19 | Words for: sudden swelling of face or hands | swollen (face/hands), swelling (of/in) (the )?(face/hands), (face/facial/hand) swelling, puffy face | Used by the rules above | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| H20 | Words for: pain under the ribs on the right | under (the )?(right )?ribs, right upper, epigastric | Used by the rules above | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| H21 | Words for: cannot drink or breastfeed | can'?t (drink/breastfeed/feed), cannot (drink/breastfeed/feed), unable to (drink/breastfeed/feed), not (drinking/breastfeeding/feeding), refus(es/ing) (to )?(drink/feed/breastfeed) | Used by the rules above | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| H22 | Words for: fever | (?<!hay )fever, high temperature, hot body | Used by the rules above | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| H23 | Words for: chills | chills, shiver, rigors? | Used by the rules above | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| H24 | Words for: stiff neck | stiff neck, neck (is )?stiff, neck stiffness | Used by the rules above | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| H25 | Words for: rash | rash, purpur, petechia | Used by the rules above | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| H26 | Words for: cough | cough | Used by the rules above | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| H27 | Words for: coughing blood | cough(s/ing)? (up )?blood, blood in (the )?sputum, ha?emoptysis | Used by the rules above | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| H28 | Words for: night sweats | night sweat, sweat(s/ing)? at night | Used by the rules above | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| H29 | Words for: weight loss | weight loss, losing weight, lost weight | Used by the rules above | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| H30 | Words for: painful urination | (pain/burning)[a-z ]* (passing urine/urinat/peeing), dysuria | Used by the rules above | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |

## I. Possible illnesses (Stage 4) - how they are ranked

Health workers only; information, never changes the safety level. The facts come from the knowledge base (reviewed separately with the review pack). The points below are Ironclad's own and decide the ORDER only.

| ID | Rule | Current value | Result | Source | Basis | Advisor decision |
|---|---|---|---|---|---|---|
| I1 | Points for a sign that fits | strong 3, moderate 2, weak 1 | Adds to the illness's total | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| I2 | Points taken away when a 'points away' sign is present | 2 | Lowers the total; shown under 'does not fit' | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| I3 | Points taken away when a strong sign is answered No | 1 | Lowers the total; shown under 'does not fit' | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| I4 | When an illness is shown | at least 1 fitting sign(s) | Shown with every reason; illnesses with a danger sign present are listed first; equal points -> the bigger share of the illness's signs fitting goes first | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |

## J. Checks on every AI answer (Stage 5)

The AI answers in fixed boxes. A line that breaks a rule is removed before anyone sees it, and the screen says what was removed. The AI can never change the safety level or the list of possible illnesses.

| ID | Rule | Current value | Result | Source | Basis | Advisor decision |
|---|---|---|---|---|---|---|
| J1 | Lines that lower urgency are removed | e.g. 'not urgent', 'can go home', 'no need to refer', 'looks fine', 'can wait' | Removed and reported | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| J2 | Lines that sound like a diagnosis are removed | e.g. 'the patient has', 'diagnosis is', 'diagnosed with' | Removed and reported | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| J3 | Medicine advice is removed | doses (e.g. '500 mg', '5 ml'), how often to take, stopping or changing medicines | Removed and reported | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| J4 | Illnesses using an id that is not in the software's list are removed | the AI must use the list's exact ids, or an empty id for an illness outside the Ironclad library (shown as 'not in the Ironclad library') | Removed and reported | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| J5 | Most items kept in each box | top 3 most likely 3, all possibilities 10, questions 5, missing information 5, extra warnings 3; each line at most 600 characters | Extra items dropped and reported | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| J6 | Danger signs left out of the AI's top 3 | an illness in the software's list with a danger sign present that is not in the AI's top 3 | The software adds a reminder above the AI answer so it is not overlooked | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |

## K. What patients see after a safety check (decision D34)

Patients see the danger level, the danger combinations and what they can lead to, the ranked list of possible illnesses, and the TYPE of specialist doctor for each. Ironclad never names a real doctor. Always shown with 'this is not a diagnosis'.

| ID | Rule | Current value | Result | Source | Basis | Advisor decision |
|---|---|---|---|---|---|---|
| K1 | Where to go first, by danger level | URGENT: Do not wait for an appointment. Go to the nearest hospital emergency unit now, or call 10177 for an ambulance (112 from a mobile phone).; PRIORITY: See a nurse or doctor at your clinic, or a GP (family doctor), TODAY. They can refer you to the specialist if needed.; NONE: If you are worried or it does not get better, visit your clinic or a GP (family doctor). They can refer you to the specialist if needed. | Shown to the patient; never calmer than the danger level | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| K2 | An illness with a danger sign present | at least PRIORITY wording ('today') | Shown to the patient under that illness | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| K3 | Children | under 18: children's doctor - a paediatrician named first | Shown to the patient | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| K4 | Specialist type for illness 'malaria' | infection specialist - an infectious diseases physician | Shown to the patient | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| K5 | Specialist type for illness 'meningitis-acute' | brain and nerve specialist (neurologist) or infection specialist | Shown to the patient | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| K6 | Specialist type for illness 'pneumonia-adult' | chest (lung) specialist - a pulmonologist | Shown to the patient | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| K7 | Specialist type for illness 'pulmonary-tb-adult' | chest (lung) specialist - a pulmonologist | Shown to the patient | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| K8 | Specialist type for illness 'tick-bite-fever' | infection specialist - an infectious diseases physician | Shown to the patient | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| K9 | Specialist type for illness 'tonsillitis-pharyngitis' | ear, nose and throat specialist - an ENT specialist | Shown to the patient | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| K10 | Specialist type for illness 'typhoid-fever' | infection specialist - an infectious diseases physician | Shown to the patient | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| K11 | Specialist type for illness 'urinary-tract-infection' | urine and bladder specialist - a urologist | Shown to the patient | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| K12 | Specialist type for danger combination 'crb65' | chest (lung) specialist - a pulmonologist | Shown to the patient | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| K13 | Specialist type for danger combination 'meningitis' | hospital emergency doctor first; later a brain and nerve specialist (neurologist) or infection specialist | Shown to the patient | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| K14 | Specialist type for danger combination 'qsofa' | hospital emergency doctor first; later an infection specialist or intensive care doctor | Shown to the patient | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| K15 | Specialist type for danger combination 'tb' | chest (lung) specialist - a pulmonologist | Shown to the patient | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| K16 | Extra note for 'pulmonary-tb-adult' | Public clinics test for TB. | Shown to the patient | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |
| K17 | Extra note for 'tb' | Public clinics test for TB. | Shown to the patient | Ironclad decision | Ironclad draft - no published number | [ ] Approve  [ ] Change: |

## Sign-off

| | |
|---|---|
| Clinical advisor name | |
| Registration (HPCSA / SANC) number | |
| Signature | |
| Date | |
