## UC5: Ineligible items explained with policy, then recovery

**Goal:** Customer tries an expired order, then a non-returnable item, then succeeds with a valid reason  
**Prior context:** New session. ORD-10003 delivered 52 days ago; ORD-10005 is innerwear; 15 Dec has no pickup capacity.  
**Result:** PASS (13/13 checks)

**[1] User:** I want to return ORD-10003  
*NLU: intent=start_return entities={'order_id': 'ORD-10003'} · acts=order_found, ineligible, ask_other_order · 0.079 ms*

**Assistant:**
```text
I found order ORD-10003: Urban denim jacket (L), delivered on Tue 20 Oct 2026.

Sorry, I can't start a return for the Urban denim jacket: it was delivered on Tue 20 Oct 2026, 52 days ago, and the return window for this category is 30 days [RP-1].

If you'd like to return something from a different order, tell me that order ID.
```

**[2] User:** ok what about ORD-10005  
*NLU: intent=inform entities={'order_id': 'ORD-10005'} · acts=order_found, ask_reason · 0.055 ms*

**Assistant:**
```text
I found order ORD-10005: Comfort cotton innerwear (pack of 3) (M), delivered on Sun 06 Dec 2026.

What's the reason for returning the Comfort cotton innerwear (pack of 3)?
1. damaged on arrival
2. defective / not working
3. wrong item delivered
4. size or fit issue
5. not as described
6. changed my mind
```

**[3] User:** I changed my mind  
*NLU: intent=inform entities={'reason': 'changed_mind'} · acts=ineligible, ask_other_reason_or_item · 0.048 ms*

**Assistant:**
```text
Sorry, I can't start a return for the Comfort cotton innerwear (pack of 3): innerwear items are non-returnable unless they arrived damaged or the wrong item was sent [RP-2].

If there's a different reason (for example the item is damaged or defective), tell me; or you can say 'start over' to return something else.
```

**[4] User:** actually it arrived torn  
*NLU: intent=inform entities={'reason': 'damaged'} · acts=eligible, ask_resolution · 0.054 ms*

**Assistant:**
```text
Good news: the Comfort cotton innerwear (pack of 3) can be returned for 'damaged on arrival'. It was delivered 5 days ago, inside the 30-day window [RP-1].

How would you like this resolved?
1. Refund: Rs 599, 5-7 business days after pickup [RP-5.1]
2. Exchange: no fee, replacement dispatched within 2 business days of pickup [RP-5.3]
3. Store credit: Rs 599, within 24 hours of pickup [RP-5.2]
```

**[5] User:** store credit  
*NLU: intent=inform entities={'resolution': 'store_credit'} · acts=ask_pickup_date · 0.063 ms*

**Assistant:**
```text
When should the courier pick it up? The next available days are:
1. Sat 12 Dec 2026
2. Mon 14 Dec 2026
3. Wed 16 Dec 2026
(Or name another day within the next week; no pickups on Sundays [RP-7].)
```

**[6] User:** 15 dec  
*NLU: intent=inform entities={'pickup_date': '2026-12-15'} · acts=pickup_unavailable · 0.078 ms*

**Assistant:**
```text
I can't book a pickup on Tue 15 Dec 2026: that day is fully booked [RP-7]. Available days nearby: Mon 14 Dec 2026, Wed 16 Dec 2026, Thu 17 Dec 2026.
```

**[7] User:** 16 dec  
*NLU: intent=inform entities={'pickup_date': '2026-12-16'} · acts=confirm_summary · 0.052 ms*

**Assistant:**
```text
Please review your return request:
- Order: ORD-10005
- Item: Comfort cotton innerwear (pack of 3) (M), Rs 599
- Reason: damaged on arrival
- Resolution: Store credit of Rs 599 to your Kartly wallet, within 24 hours of pickup [RP-5.2]
- Pickup: Wed 16 Dec 2026
Shall I submit it? (yes / no, or tell me what to change)
```

**[8] User:** yes  
*NLU: intent=affirm entities={} · acts=return_created · 0.049 ms*

**Assistant:**
```text
Done: your return is booked. Return ID: RET-500002 (status: pickup scheduled).
- Order: ORD-10005
- Item: Comfort cotton innerwear (pack of 3) (M), Rs 599
- Reason: damaged on arrival
- Resolution: Store credit of Rs 599 to your Kartly wallet, within 24 hours of pickup [RP-5.2]
- Pickup: Wed 16 Dec 2026
Please pack the item with its tags and original packaging; the courier checks it at pickup [RP-8]. You can ask me for the status of RET-500002 at any time.
```

**Backend record created:** `{'return_id': 'RET-500002', 'order_id': 'ORD-10005', 'item_id': 'ORD-10005-1', 'item_name': 'Comfort cotton innerwear (pack of 3)', 'reason': 'damaged', 'resolution': 'store_credit', 'exchange_variant': None, 'pickup_date': '2026-12-16', 'refund_amount': 599, 'fee': 0, 'status': 'pickup_scheduled', 'created_on': '2026-12-11'}`
