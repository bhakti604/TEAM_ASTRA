# Officer sign-in and departments

The 60 real local accounts (20 departments, 3 levels) signed in through the normal sign-in on a copy of the database. Their passwords were read in memory from the handover file outside the project and appear nowhere in the results. The administrator account of the project was not used; the administrator checks ran with a test administrator, so the real administrator password needs one sign-in by hand.

**60 of 60** department accounts signed in and showed the right department, level and queue.

| User name | Department | Level | Signed in | Cases in the queue | Cases of others | Coordination desk |
|---|---|---|---|---|---|---|
| pwd001 | D001 | DUTY | yes | 4 | 0 | closed |
| pwd.supervisor | D001 | SUPERVISOR | yes | 4 | 0 | open |
| pwd.senior | D001 | SENIOR | yes | 4 | 0 | open |
| water001 | D002 | DUTY | yes | 2 | 0 | closed |
| water.supervisor | D002 | SUPERVISOR | yes | 2 | 0 | open |
| water.senior | D002 | SENIOR | yes | 2 | 0 | open |
| officer001 | D003 | DUTY | yes | 8 | 0 | closed |
| sanitation.supervisor | D003 | SUPERVISOR | yes | 8 | 0 | open |
| sanitation.senior | D003 | SENIOR | yes | 8 | 0 | open |
| health001 | D004 | DUTY | yes | 0 | 0 | closed |
| health.supervisor | D004 | SUPERVISOR | yes | 0 | 0 | open |
| health.senior | D004 | SENIOR | yes | 0 | 0 | open |
| electricity001 | D005 | DUTY | yes | 3 | 0 | closed |
| electricity.supervisor | D005 | SUPERVISOR | yes | 3 | 0 | open |
| electricity.senior | D005 | SENIOR | yes | 3 | 0 | open |
| revenue001 | D006 | DUTY | yes | 0 | 0 | closed |
| revenue.supervisor | D006 | SUPERVISOR | yes | 0 | 0 | open |
| revenue.senior | D006 | SENIOR | yes | 0 | 0 | open |
| rural001 | D007 | DUTY | yes | 0 | 0 | closed |
| rural.supervisor | D007 | SUPERVISOR | yes | 0 | 0 | open |
| rural.senior | D007 | SENIOR | yes | 0 | 0 | open |
| municipal001 | D008 | DUTY | yes | 0 | 0 | closed |
| municipal.supervisor | D008 | SUPERVISOR | yes | 0 | 0 | open |
| municipal.senior | D008 | SENIOR | yes | 0 | 0 | open |
| wcd001 | D009 | DUTY | yes | 0 | 0 | closed |
| wcd.supervisor | D009 | SUPERVISOR | yes | 0 | 0 | open |
| wcd.senior | D009 | SENIOR | yes | 0 | 0 | open |
| social001 | D010 | DUTY | yes | 0 | 0 | closed |
| social.supervisor | D010 | SUPERVISOR | yes | 0 | 0 | open |
| social.senior | D010 | SENIOR | yes | 0 | 0 | open |
| education001 | D011 | DUTY | yes | 0 | 0 | closed |
| education.supervisor | D011 | SUPERVISOR | yes | 0 | 0 | open |
| education.senior | D011 | SENIOR | yes | 0 | 0 | open |
| transport001 | D012 | DUTY | yes | 0 | 0 | closed |
| transport.supervisor | D012 | SUPERVISOR | yes | 0 | 0 | open |
| transport.senior | D012 | SENIOR | yes | 0 | 0 | open |
| agriculture001 | D013 | DUTY | yes | 0 | 0 | closed |
| agriculture.supervisor | D013 | SUPERVISOR | yes | 0 | 0 | open |
| agriculture.senior | D013 | SENIOR | yes | 0 | 0 | open |
| animal001 | D014 | DUTY | yes | 0 | 0 | closed |
| animal.supervisor | D014 | SUPERVISOR | yes | 0 | 0 | open |
| animal.senior | D014 | SENIOR | yes | 0 | 0 | open |
| food001 | D015 | DUTY | yes | 0 | 0 | closed |
| food.supervisor | D015 | SUPERVISOR | yes | 0 | 0 | open |
| food.senior | D015 | SENIOR | yes | 0 | 0 | open |
| police001 | D016 | DUTY | yes | 0 | 0 | closed |
| police.supervisor | D016 | SUPERVISOR | yes | 0 | 0 | open |
| police.senior | D016 | SENIOR | yes | 0 | 0 | open |
| women001 | D017 | DUTY | yes | 1 | 0 | closed |
| women.supervisor | D017 | SUPERVISOR | yes | 1 | 0 | open |
| women.senior | D017 | SENIOR | yes | 1 | 0 | open |
| child001 | D018 | DUTY | yes | 0 | 0 | closed |
| child.supervisor | D018 | SUPERVISOR | yes | 0 | 0 | open |
| child.senior | D018 | SENIOR | yes | 0 | 0 | open |
| disaster001 | D019 | DUTY | yes | 0 | 0 | closed |
| disaster.supervisor | D019 | SUPERVISOR | yes | 0 | 0 | open |
| disaster.senior | D019 | SENIOR | yes | 0 | 0 | open |
| district001 | D020 | DUTY | yes | 24 | 0 | open |
| district.supervisor | D020 | SUPERVISOR | yes | 24 | 0 | open |
| district.senior | D020 | SENIOR | yes | 24 | 0 | open |

## One complaint for every department

| ID | What was tested | Expected | What happened | Status |
|---|---|---|---|---|
| DEP-D001 | Routing: The road is full of potholes near the market in Loha since 5 days | D001 is responsible | {"id": "GRV-2026-00001", "category": "C001", "department": "D001", "assigned at once": true, "gate": "R4_AUTO_OK", "level": 20.8} | PASS |
| DEP-D002 | Routing: The water pipeline is leaking near the temple in Kinwat for 3 days | D002 is responsible | {"id": "GRV-2026-00002", "category": "C003", "department": "D002", "assigned at once": true, "gate": "R4_AUTO_OK", "level": 20.8} | PASS |
| DEP-D003 | Routing: Garbage has not been collected near the school in Umri for 3 days | D003 is responsible | {"id": "GRV-2026-00003", "category": "C006", "department": "D003", "assigned at once": true, "gate": "R4_AUTO_OK", "level": 16.0} | PASS |
| DEP-D004 | Routing: The primary health centre in Mukhed has no doctor and no medicine for 5 days | D004 is responsible | {"id": "GRV-2026-00004", "category": "C011", "department": "D004", "assigned at once": true, "gate": "R4_AUTO_OK", "level": 13.9} | PASS |
| DEP-D005 | Routing: The streetlight near the temple in Biloli has not worked for 5 days | D005 is responsible | {"id": "GRV-2026-00005", "category": "C009", "department": "D005", "assigned at once": true, "gate": "R4_AUTO_OK", "level": 16.7} | PASS |
| DEP-D006 | Routing: My income certificate is delayed at the tehsil office in Kandhar for 20 days | D006 is responsible | {"id": "GRV-2026-00006", "category": "C013", "department": "D006", "assigned at once": true, "gate": "R4_AUTO_OK", "level": 6.9} | PASS |
| DEP-D007 | Routing: The gram panchayat office in our village in Hadgaon does not give any service for 10 days | D007 is responsible | {"id": "GRV-2026-00007", "category": "C015", "department": "D007", "assigned at once": false, "gate": "R3_LOW_CONFIDENCE", "level": 13.9} | PASS |
| DEP-D008 | Routing: The public park in Nanded city is not maintained, the benches are broken for a month | D008 is responsible | {"id": "GRV-2026-00008", "category": "C016", "department": "D008", "assigned at once": true, "gate": "R4_AUTO_OK", "level": 6.9} | PASS |
| DEP-D009 | Routing: no category exists for this department | D009 is responsible | No category of policy V1, V2, V3 or V4 names D009, so nothing is routed there automatically; harassment goes to D017 and child protection to D018. An administrator can assign a case by hand. | NOT IMPLEMENTED (P2) |
| DEP-D010 | Routing: My scholarship scheme application is delayed for 2 months in Bhokar | D010 is responsible | {"id": "GRV-2026-00009", "category": "C019", "department": "D010", "assigned at once": true, "gate": "R4_AUTO_OK", "level": 13.9} | PASS |
| DEP-D011 | Routing: The government school building roof in Naigaon is damaged for one month | D011 is responsible | {"id": "GRV-2026-00010", "category": "C020", "department": "D011", "assigned at once": true, "gate": "R4_AUTO_OK", "level": 16.0} | PASS |
| DEP-D012 | Routing: The bus stop shelter in Degloor is broken for 10 days | D012 is responsible | {"id": "GRV-2026-00011", "category": "C021", "department": "D012", "assigned at once": true, "gate": "R4_AUTO_OK", "level": 13.9} | PASS |
| DEP-D013 | Routing: The canal for irrigation in Loha is not maintained and fields are dry for 10 days | D013 is responsible | {"id": "GRV-2026-00012", "category": "C023", "department": "D013", "assigned at once": true, "gate": "R4_AUTO_OK", "level": 20.8} | PASS |
| DEP-D014 | Routing: There is no veterinary doctor for our cattle in Kinwat for 6 days | D014 is responsible | {"id": "GRV-2026-00013", "category": "C024", "department": "D014", "assigned at once": true, "gate": "R4_AUTO_OK", "level": 13.9} | PASS |
| DEP-D015 | Routing: The ration shop in Mudkhed does not give grain for 2 weeks | D015 is responsible | {"id": "GRV-2026-00014", "category": "C025", "department": "D015", "assigned at once": true, "gate": "R4_AUTO_OK", "level": 13.9} | PASS |
| DEP-D016 | Routing: A man threatened to kill our family with a knife in Dharmabad yesterday | D016 is responsible | {"id": "GRV-2026-00015", "category": "C026", "department": "D016", "assigned at once": false, "gate": "R1_SENSITIVE", "level": 33.3} | PASS |
| DEP-D017 | Routing: A man follows women near the college in Nanded every evening and harasses them | D017 is responsible | {"id": "GRV-2026-00016", "category": "C017", "department": "D017", "assigned at once": false, "gate": "R1_SENSITIVE", "level": 38.3} | PASS |
| DEP-D018 | Routing: A child is made to work at a tea stall in Mahur, this is child labour, for 2 months | D018 is responsible | {"id": "GRV-2026-00017", "category": "C018", "department": "D018", "assigned at once": false, "gate": "R1_SENSITIVE", "level": 38.3} | PASS |
| DEP-D019 | Routing: Flood water has entered houses in Himayatnagar since yesterday | D019 is responsible | {"id": "GRV-2026-00018", "category": "C027", "department": "D019", "assigned at once": true, "gate": "R4_AUTO_OK", "level": 33.3} | PASS |
| DEP-D020 | Routing: My earlier complaint was sent to the wrong department in Ardhapur 5 days ago | D020 is responsible | {"id": "GRV-2026-00019", "category": "C028", "department": "D020", "assigned at once": true, "gate": "R4_AUTO_OK", "level": 6.9} | PASS |
| DEP-ISO | Isolation: 19 officers open every case of every other department by address (6 pages each) | All refused | {"own cases seen": 18, "leaks": [], "direct requests refused": 2058} | PASS |
| DEP-WRITE | Isolation: Sanitation officer changes a water case | All refused | {"assign": 403, "status": 403, "reply": 403} | PASS |
| DEP-ADMIN | Administrator only: Duty officer calls administrator functions | Refused | {"/api/officers": 403, "/api/policy/activate": 403, "/api/audit-logs": 403, "/api/drill/start": 403, "/api/ledger/demo-tamper": 403} | PASS |
| DEP-CLOSED | Officer pages closed: 15 officer endpoints without sign-in and as a citizen | 401 or 403 | 15 pages refused without sign-in and with a citizen sign-in | PASS |
| DEP-TOKEN | Changed token: Altered signature, invented role header | 401 | [401, 401] | PASS |
| DEP-OFF | Deactivated account: Administrator switches an account off | Old session and new sign-in both refused | [401, 401] | PASS |
| DEP-TALUKA | Jurisdiction: Officer limited to Kandhar | Kandhar visible, Loha refused | [200, 403] | PASS |

## Other sign-in checks

| ID | What was tested | Expected | What happened | Status |
|---|---|---|---|---|
| OFF-WRONG | Wrong password: Wrong password and unknown name | Same refusal for both | [401, 401] | PASS |
