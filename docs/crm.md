# Use it in a CRM (example: Salesforce Service Cloud)

The simple table is almost as good as the model and needs no server, so it is what goes to production first.

## Fields on Case

| Field | Type | Filled by |
|---|---|---|
| `Problem__c` | Picklist, same values as `problem` in the table | Agent or web form, at opening |
| `Risk__c` | Percent | Automation, from the table |
| `Risk_Queue__c` | Picklist: high, medium, standard | Automation, from the table |
| `Customer_Result__c` | Picklist: resolved, not resolved, no answer | Survey after closing |

`Customer_Result__c` is the one that matters most: without it the table cannot be updated or tested.

## Flow

1. Load `crm/risk_table.csv`, filtered to the company, as a Custom Metadata Type or a decision table.
2. A record-triggered Flow on Case reads the problem and fills `Risk__c` and `Risk_Queue__c`. No match: standard queue.
3. Omni-Channel sends each queue to a group.

| Queue | Complaints | Who | Target |
|---|---|---|---|
| High | 10% | Senior agents with power to refund and cancel | One owner until the end; call before writing the answer |
| Medium | 30% | Experienced agents | Answer in 5 to 7 days, reviewed |
| Standard | 60% | General team, templates | Answer within the legal limit |

The targets follow the data: answering on the first day is not better than answering in the first week, so the time is better spent on the quality of the answer.

## How to know if it works

Send half of the high-risk complaints to the senior queue and half to the usual one, chosen at random, for eight weeks. Compare the share not resolved. This project shows which complaints are at risk; only this test shows how many can be saved.

With 5,000 complaints a month, 500 go to the high queue: about 374 of them would end badly, against 311 if they were picked at random.
