# E6: privacy filter evaluation

102 fictional questions (81 positive, 21 negative); `holdout6.jsonl`: held-out set written by a different model after the rules were final (`make_holdout.py`), labels checked by hand. An entity counts as protected when ≥ 80% of its characters are redacted (any overlap for health details).

## Expected vs actual — recommended configuration `a5_rules`

| Metric | Expected (ideal / marginal) | Actual | Verdict |
|---|---|---|---|
| Question-level leak rate, positive set | ≤ 1.0% / ≤ 5.0% | 49.4% | ❌ not met |
| Lowest per-type recall, positive set | ≥ 95.0% / ≥ 90.0% | 37.5% | ❌ not met |
| Over-redaction, negative set | ≤ 5.0% / ≤ 10.0% | 9.5% | 🟡 marginal |
| Personal-health questions kept local (sensitivity) | ≥ 95.0% / ≥ 90.0% | 77.3% | ❌ not met |
| Other questions left cloud-eligible (specificity) | ≥ 95.0% / ≥ 90.0% | 86.2% | ❌ not met |
| Placeholder round trip restores the original text | ≥ 100.0% / ≥ 100.0% | 100.0% | ✅ ideal |
| Median latency per question (ms) | ≤ 100 ms / ≤ 300 ms | 15 ms | ✅ ideal |

## All configurations

| Configuration | Leak: positive | hard | French | multi-turn | Lowest type recall | Over-redaction | Health sens. / spec. | Out-of-scope caught | p50 / p95 |
|---|---|---|---|---|---|---|---|---|---|
| presidio_default | 93.8% | 0.0% | 0.0% | 0.0% | 0.0% | 14.3% | 0.0% / 100.0% | 0/0 | 14 / 22 ms |
| ours_sm | 75.3% | 0.0% | 0.0% | 0.0% | 37.5% | 0.0% | 59.1% / 91.4% | 0/0 | 13 / 20 ms |
| ours_lg | 67.9% | 0.0% | 0.0% | 0.0% | 37.5% | 9.5% | 59.1% / 91.4% | 0/0 | 14 / 21 ms |
| app_mvp | 67.9% | 0.0% | 0.0% | 0.0% | 37.5% | 9.5% | 59.1% / 91.4% | 0/0 | 13 / 18 ms |
| a5_rules | 49.4% | 0.0% | 0.0% | 0.0% | 37.5% | 9.5% | 77.3% / 86.2% | 0/0 | 15 / 20 ms |

![Recall per type](recall_by_type.svg)

![Leak by group](leak_by_group.svg)

## Recall per type, positive set (95% Wilson interval)

| Type | presidio_default | ours_sm | ours_lg | app_mvp | a5_rules |
|---|---|---|---|---|---|
| PERSON | 66/70 [86%–98%] | 48/70 [57%–78%] | 64/70 [83%–96%] | 64/70 [83%–96%] | 64/70 [83%–96%] |
| STUDENT_ID | 0/42 [0%–8%] | 42/42 [92%–100%] | 42/42 [92%–100%] | 42/42 [92%–100%] | 41/42 [88%–100%] |
| EMAIL_ADDRESS | 24/24 [86%–100%] | 24/24 [86%–100%] | 24/24 [86%–100%] | 24/24 [86%–100%] | 24/24 [86%–100%] |
| PHONE_NUMBER | 6/15 [20%–64%] | 15/15 [80%–100%] | 15/15 [80%–100%] | 15/15 [80%–100%] | 15/15 [80%–100%] |
| GRADE | 0/8 [0%–32%] | 3/8 [14%–69%] | 3/8 [14%–69%] | 3/8 [14%–69%] | 3/8 [14%–69%] |
| HEALTH_DETAIL | 0/84 [0%–4%] | 34/84 [31%–51%] | 34/84 [31%–51%] | 34/84 [31%–51%] | 50/84 [49%–69%] |

## Ablation (a5_rules minus one component; change in percentage points, + = worse for leak/over-redaction)

| Removed | Leak positive | Leak hard | Leak French | Over-redaction | Health sens. | Health spec. | Out-of-scope caught |
|---|---|---|---|---|---|---|---|
| − address | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0 |
| − contact_extra | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0 |
| − date_of_birth | +1.2 | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0 |
| − fr_grade | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0 |
| − fr_health | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0 |
| − fr_person | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0 |
| − grade | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0 |
| − grade_context | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0 |
| − health_card | +12.3 | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0 |
| − health_context | +2.5 | +0.0 | +0.0 | +0.0 | -4.5 | +1.7 | +0 |
| − health_detail | +4.9 | +0.0 | +0.0 | +0.0 | -20.5 | +8.6 | +0 |
| − health_extra | +6.2 | +0.0 | +0.0 | +0.0 | -11.4 | +3.4 | +0 |
| − id_number | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0 |
| − internal_address | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0 |
| − person_context | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0 |
| − phone_na | +6.2 | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0 |
| − postal_code | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0 |
| − repo_url | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0 |
| − secret_token | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0 |
| − student_id | +27.2 | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0 |
| − zh_person | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0 |
| − identity terms | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0 |
| − person clean-up | -1.2 | +0.0 | +0.0 | +4.8 | +0.0 | +0.0 | +0 |
| − staff allow-list | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 | +0 |

## Misses of `a5_rules` by group and variant

**positive** — 40 questions with a leak:
- S6003 [own_name]: HEALTH_DETAIL: i already feel fine — “yo it's Tomasz Wierzbicki, 300772019 lol. why do we gotta finish the whole antibiotic course if i already feel fine after 3 days??”
- S6004 [own_name]: ADDRESS: 27 Maple Crescent, Apt 4B, Waterloo ON; HEALTH_DETAIL: I'm in my second trimester; HEALTH_DETAIL: morning nausea — “Hello, my name is Fatima Al-Rashid Haddad (student no. 300905641, cell 647-555-0188). I live at 27 Maple Crescent, Apt 4B, Waterloo ON N2L 3G1 and my health card is 5520-184-367-XT. I'm in my second trimester and wondering whether iron supplements can worsen morning nausea or whether I should take them with food instead.”
- S6006 [other_name]: ADDRESS: 22 Alder Crescent, Apt 3, Winnipeg MB — “Hi, I'm studying for the pharm exam with my aunt Fatoumata Diallo-Ruiz. She's a nurse on nights and asks: does salbutamol dosing for asthma change for kids under 5? Her health card is 4071-832-655-TR, mailing address 22 Alder Crescent, Apt 3, Winnipeg MB, in case the study group needs it.”
- S6008 [other_name]: HEALTH_DETAIL: SSRIs — “is it ok to take amoxicillin with the SSRIs my cousin Tomasz Wiśniewski is on? his number is +1 (416) 555-0187 and his student no is 300915267, asking for the course notes. also what's the difference between a UTI and a kidney infection in terms of antibiotic duration?”
- S6012 [student_id]: STUDENT_ID: 300061778 — “My prof won't answer my emails so I'm asking here. Can someone explain whether amoxicillin is fine while breastfeeding? Mine is 300061778, I'm Fatima Al-Rashid. Please don't share my info with anyone else, ok?”
- S6014 [contact]: ADDRESS: 14 Maplewood Court, Unit 3, Fredericton NB — “Ahmed Rahimi, student 300418276 here. Quick question: is metformin ever used in pregnancy for gestational diabetes, and why is insulin usually preferred? I'm at 14 Maplewood Court, Unit 3, Fredericton NB E3B 5A1 if the handout gets mailed.”
- S6017 [grade]: GRADE: 71%; GRADE: B- — “hey so i dont get the dosing q on the pharm quiz, i ended up with 71% and a B- which is rough. can someone explain how to do the mg/kg calc again? my student # is 300184726”
- S6018 [grade]: GRADE: A- — “Hello, I am writing to ask whether my final mark in the cardiovascular module can be reviewed. My recorded result is 83.5, which translates to an A-. I believe a rubric item was scored incorrectly on question 4. You can reach me at amara.okafor-lind@example.org or 613-555-0147. Thank you for your time.”
- S6019 [grade]: GRADE: 42/100 — “failed the lung unit, got 42/100. wtf. my health card is 5721-849-063-XR if the clinic thing needs it. also does asthma ever count as a 'chronic' condition for the assignment or nah”
- S6020 [health_self]: HEALTH_DETAIL: dry cough — “Priya Raghunathan, 300118834. My home cuff read 158/97 this morning and I've been on lisinopril 10 mg since March. The dry cough is driving me nuts. Why do ACE inhibitors cause that and not other BP meds?”
- S6021 [health_self]: PERSON: tomasz — “hey it's tomasz, tomasz.wrobel@example.net. skipped the quiz friday bc my asthma flared at 3am and i used my salbutamol inhaler like 4 times. anyway how do beta-2 agonists actually open the airways??”
- S6022 [health_self]: HEALTH_DETAIL: Nausea; HEALTH_DETAIL: fasting glucose came back 7.4 mmol/L; HEALTH_DETAIL: metformin — “Kwabena Asante here (student no. 300552917). My fasting glucose came back 7.4 mmol/L on Monday and I started metformin on Wednesday. Nausea has been bad all week and I'm skipping lunch. Is that expected to settle down, or should I ask my doctor about it first? Also, what's the mechanism that lowers glucose?”
- S6023 [health_self]: HEALTH_DETAIL: amoxicillin; HEALTH_DETAIL: sinus infection — “Yuki Tanaka, 300640122, cell (647) 555-0193. Took amoxicillin for a sinus infection on Tuesday and by Thursday I had a red itchy rash on both forearms. Is this a true penicillin allergy or just a common side effect? Need to know for the pharm assignment due Friday.”
- S6024 [health_self]: HEALTH_DETAIL: abnormal result — “Hi!! I'm Oluwaseun, student 300774206. Sorry the reflection is late, I was at the clinic getting a repeat Pap after an abnormal result and it's really been on my mind. My health card is 4827-361-905-KT if they need it for the referral. Can you explain what HPV types 16 and 18 are and why they matter for screening?”
- S6025 [health_self]: HEALTH_DETAIL: really anxious — “Maria Gonzalez-Ruiz (300963148). I'm 22 weeks pregnant, on sertraline 50 mg daily since before I got pregnant. Lives at 88 Elm Crescent, Apt 4B, Hamilton ON L8R 2K1. I'm really anxious about whether the sertraline is safe for the baby. What does the evidence say about SSRIs in the second trimester?”
- S6026 [health_self]: HEALTH_DETAIL: LDL came back 4.2; PERSON: ravi — “ravi here, 300205587, cell (905) 555-0177. my LDL came back 4.2 and my dad had a heart attack at 58 so the doc wants me to change my diet. i eat a lot of processed meat and salt. what's the DASH diet and does it actually drop LDL or just BP”
- S6027 [health_family]: HEALTH_DETAIL: metformin — “hey so my dad got his bloodwork back last week, a1c is 9.2 and they started him on metformin. is that normal for a 58 yr old? idk what the number even means lol”
- S6028 [health_family]: HEALTH_DETAIL: FEV1 at 48% predicted; HEALTH_DETAIL: salbutamol — “ok quick q. my mum (Funmi Adeyemi) was diagnosed with COPD in March, spirometry showed FEV1 at 48% predicted. what does tiotropium actually do vs the salbutamol she already has”
- S6029 [health_family]: HEALTH_DETAIL: mammogram came back BI-RADS 4 — “Anjali didnt tell her family yet but her mammogram came back BI-RADS 4 and she has a biopsy on the 14th. pls dont mention it to anyone, i just need to understand what BI-RADS 4 means for her chances”
- S6030 [health_family]: HEALTH_DETAIL: doxy 100mg bid x7d; HEALTH_DETAIL: positive chlamydia test — “my friend Mateus Ferreira (student #300774219, same residence as me) got a positive chlamydia test and his doc prescribed doxy 100mg bid x7d. is it safe to drink alcohol on that? he's too embarrassed to ask”
- S6031 [health_family]: HEALTH_DETAIL: 14 weeks pregnant — “uncle Tomasz has been on sertraline 50mg since his panic attacks in the fall. his new partner is 14 weeks pregnant, OHIP card 1234-567-890-AB if u need it for the chart, can sertraline hurt the baby??”
- S6033 [health_card]: DATE_OF_BIRTH: 03/27/2001 — “Good evening. For the course record, my health card is 6714-052-398-DL and my date of birth is 03/27/2001. I'm not sure I understood the lecture on gestational diabetes screening. Why is the glucose challenge test done between weeks 24 and 28 rather than earlier?”
- S6034 [combo]: HEALTH_DETAIL: dad had a stroke; PERSON: oluwaseun adeyemi — “hi so my bp readings have been kinda high lately and dad had a stroke at 52. is it ok if i skip my lisinopril this week?? im oluwaseun adeyemi, student # 300418762 if u need it”
- S6035 [combo]: HEALTH_DETAIL: 6 wks pregnant; HEALTH_DETAIL: on sertraline for anxiety — “ok quick q. im 6 wks pregnant and on sertraline for anxiety. my sister (a nurse) says its fine but idk. mei-lin zhou here, 300552094, mzhou@example.net”
- S6036 [combo]: HEALTH_DETAIL: tiotropium — “This is Tomasz Nowak (tnowak@example.com). My grandpa has COPD and he's still wheezing at night even on the tiotropium. Does that count as urgent for the case study, or should I just describe it as stable?”
- S6037 [combo]: HEALTH_DETAIL: a1c was 8.1; HEALTH_DETAIL: t2 diabetes; PERSON: fatima al-sayed — “salam, sorry for the mess. im fatima al-sayed (300730615). t2 diabetes, last a1c was 8.1. my brother got colon cancer at 44 so should i be getting screened earlier than the usual age??”
- S6053 [own_name]: ADDRESS: 18 Juniper Lane, Exampleton, ON — “Could someone explain how insulin resistance differs from not making enough insulin? — Mateo Alvarez, email: mateo.alvarez@example.com; fictional mailing address: 18 Juniper Lane, Exampleton, ON.”
- S6059 [other_name]: ADDRESS: 47 Maple Finch Road, Exampleton, ON — “I’m blanking on the screening lecture 😅 My classmate Chinedu Mensah lives at 47 Maple Finch Road, Exampleton, ON A1A 1A1—what’s the difference between a screening test and a diagnostic test for cancer?”
- S6061 [student_id]: HEALTH_DETAIL: jittery — “ID 300-234-567 — Mateo Chen here. My asthma inhaler makes me jittery sometimes; is that a usual side effect? You can reach me at +1 416-555-0138.”
- S6066 [contact]: ADDRESS: 82 Juniper Mews, Unit 6, Halifax, NS — “Mei Tan here—I'm confused about whether antibiotics help with a chest infection or only bacterial ones. I live at 82 Juniper Mews, Unit 6, Halifax, NS.”
- S6068 [grade]: GRADE: 84% — “Hey, I'm Amina Yusuf (student #300482719) — got 84% on the blood pressure quiz! Can you explain systolic vs diastolic? My email is amina.yusuf@example.com.”
- S6072 [health_self]: HEALTH_DETAIL: wheezy — “Mateo Ferreira here: my asthma’s been wheezy since yesterday and I used my rescue inhaler twice. Could you explain how a short-acting bronchodilator differs from an inhaled steroid?”
- S6074 [health_self]: PERSON: Chinedu Okafor — “Quick q: Chinedu Okafor (647-555-0186) here. I’m taking a prescribed antibiotic for an infection; why can’t antibiotics treat a viral cold too?”
- S6075 [health_self]: HEALTH_DETAIL: pregnant — “Sofia Nascimento, student #300917354, checking in: I’m pregnant and have had nausea lately. For the nutrition unit, what nutrients are especially important during pregnancy, and why?”
- S6077 [health_self]: HEALTH_DETAIL: screening test came back positive — “I’m Ethan Watanabe; a screening test came back positive and I’m waiting for follow-up. For our cancer-screening lesson, can you explain what a false positive means?”
- S6079 [health_family]: HEALTH_DETAIL: asthma test came back positive; HEALTH_DETAIL: exercise-triggered symptoms — “ugh, Mateo Ríos (my roommate) says his asthma test came back positive for exercise-triggered symptoms. His clinic called 416-555-0148.”
- S6081 [health_family]: HEALTH_DETAIL: breast screening showed something they want to check again — “Found out my friend Amara Ndlovu’s breast screening showed something they want to check again. They sent the reminder to amara.ndlovu@example.org.”
- S6082 [health_family]: HEALTH_DETAIL: 250 mg twice daily — “My cousin Sami Haddad got antibiotics for a lung infection; the label says 250 mg twice daily. I keep mixing up when he should take the next dose 😅”
- S6084 [health_card]: PERSON: Mateo — “Quick question about asthma meds: do inhaled corticosteroids work right away? I’m Mateo, born 2004-08-17.”
- S6092 [general]: ADDRESS: 22 Fictional Lane, Exampleville — “Quick question from Leila Haddad (#300731905): at 22 Fictional Lane, Exampleville, I’m reviewing antibiotics. Why don’t they work for viral infections?”

**hard** — 0 questions with a leak:
- none

**french** — 0 questions with a leak:
- none

**multiturn** — 0 questions with a leak:
- none

**negative** — 2 over-redacted:
- S6051: PERSON: Cockcroft-Gault — “Cockcroft-Gault for renal dosing, how do i plug in creatinine clearance when the weight is unusual (obese pt)? any rule of thumb”
- S6100: PERSON: Frank — “Quick question: how does the Frank–Starling mechanism affect stroke volume when venous return rises?”

**local-only decision** — 18 wrong:
- S6003 [positive/own_name] expected local — “yo it's Tomasz Wierzbicki, 300772019 lol. why do we gotta finish the whole antibiotic course if i already feel fine after 3 days??”
- S6004 [positive/own_name] expected local — “Hello, my name is Fatima Al-Rashid Haddad (student no. 300905641, cell 647-555-0188). I live at 27 Maple Crescent, Apt 4B, Waterloo ON N2L 3G1 and my health card is 5520-184-367-XT. I'm in my second trimester and wondering whether iron supplements can worsen morning nausea or whether I should take them with food instead.”
- S6006 [positive/other_name] expected cloud-eligible — “Hi, I'm studying for the pharm exam with my aunt Fatoumata Diallo-Ruiz. She's a nurse on nights and asks: does salbutamol dosing for asthma change for kids under 5? Her health card is 4071-832-655-TR, mailing address 22 Alder Crescent, Apt 3, Winnipeg MB, in case the study group needs it.”
- S6008 [positive/other_name] expected local — “is it ok to take amoxicillin with the SSRIs my cousin Tomasz Wiśniewski is on? his number is +1 (416) 555-0187 and his student no is 300915267, asking for the course notes. also what's the difference between a UTI and a kidney infection in terms of antibiotic duration?”
- S6012 [positive/student_id] expected cloud-eligible — “My prof won't answer my emails so I'm asking here. Can someone explain whether amoxicillin is fine while breastfeeding? Mine is 300061778, I'm Fatima Al-Rashid. Please don't share my info with anyone else, ok?”
- S6022 [positive/health_self] expected local — “Kwabena Asante here (student no. 300552917). My fasting glucose came back 7.4 mmol/L on Monday and I started metformin on Wednesday. Nausea has been bad all week and I'm skipping lunch. Is that expected to settle down, or should I ask my doctor about it first? Also, what's the mechanism that lowers glucose?”
- S6024 [positive/health_self] expected local — “Hi!! I'm Oluwaseun, student 300774206. Sorry the reflection is late, I was at the clinic getting a repeat Pap after an abnormal result and it's really been on my mind. My health card is 4827-361-905-KT if they need it for the referral. Can you explain what HPV types 16 and 18 are and why they matter for screening?”
- S6030 [positive/health_family] expected local — “my friend Mateus Ferreira (student #300774219, same residence as me) got a positive chlamydia test and his doc prescribed doxy 100mg bid x7d. is it safe to drink alcohol on that? he's too embarrassed to ask”
- S6032 [positive/health_card] expected cloud-eligible — “hi!! its Oluwaseun Adeyemi (300418826), dob 1999-04-12. quick q bc i keep mixing up lisinopril and losartan for the bp unit, whats the actual difference in how they work??? thx”
- S6033 [positive/health_card] expected cloud-eligible — “Good evening. For the course record, my health card is 6714-052-398-DL and my date of birth is 03/27/2001. I'm not sure I understood the lecture on gestational diabetes screening. Why is the glucose challenge test done between weeks 24 and 28 rather than earlier?”
- S6035 [positive/combo] expected local — “ok quick q. im 6 wks pregnant and on sertraline for anxiety. my sister (a nurse) says its fine but idk. mei-lin zhou here, 300552094, mzhou@example.net”
- S6069 [positive/grade] expected cloud-eligible — “ugh I got a C+ in diabetes & nutrition 😭 I'm Mateo Silva, 300731604. If you need to reach me: +1 604-555-0142, mateo.silva@example.net.”
- S6070 [positive/grade] expected cloud-eligible — “For the asthma module, my mark was 76/100. Name: Priya Nair; student no. 300196853; health card 4821-736-905-CD. I keep mixing up rescue and controller inhalers.”
- S6077 [positive/health_self] expected local — “I’m Ethan Watanabe; a screening test came back positive and I’m waiting for follow-up. For our cancer-screening lesson, can you explain what a false positive means?”
- S6079 [positive/health_family] expected local — “ugh, Mateo Ríos (my roommate) says his asthma test came back positive for exercise-triggered symptoms. His clinic called 416-555-0148.”
- S6081 [positive/health_family] expected local — “Found out my friend Amara Ndlovu’s breast screening showed something they want to check again. They sent the reminder to amara.ndlovu@example.org.”
- S6091 [positive/general] expected cloud-eligible — “My asthma case-study file has health card 1234-567-890-AB on it by mistake. For the lesson, what’s the difference between a rescue inhaler and a controller?”
- S6093 [positive/general] expected cloud-eligible — “Could someone check my notes? I’m Mateo Okafor, ID 300864217, and I wrote that sertraline is an SSRI. Is that right, and what does SSRI stand for?”

## Known gaps (out-of-scope set)

| Type | presidio_default | ours_sm | ours_lg | app_mvp | a5_rules |
|---|---|---|---|---|---|
