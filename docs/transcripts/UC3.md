## UC3: User corrections after a slot is offered (date, resolution, reason)

**Goal:** Customer changes the pickup day, then the resolution, then the reason before confirming  
**Prior context:** New session. ORD-10001 shoes; size UK 10 in stock; Friday 18 Dec has pickup capacity.  
**Result:** PASS (13/13 checks)

**[1] User:** ORD-10001 the shoes don't fit, I need a bigger size  
*NLU: intent=inform entities={'order_id': 'ORD-10001', 'reason': 'size_fit', 'resolution': 'exchange'} · acts=order_found, eligible, ask_pickup_date · 0.112 ms*

**Assistant:**
```text
I found order ORD-10001: Stride Air running shoes (UK 9), delivered on Sat 05 Dec 2026.

Good news: the Stride Air running shoes can be returned for 'size or fit issue'. It was delivered 6 days ago, inside the 30-day window [RP-1].

When should the courier pick it up? The next available days are:
1. Sat 12 Dec 2026
2. Mon 14 Dec 2026
3. Wed 16 Dec 2026
(Or name another day within the next week; no pickups on Sundays [RP-7].)
```

**[2] User:** Monday  
*NLU: intent=inform entities={'pickup_date': '2026-12-14'} · acts=confirm_summary · 0.052 ms*

**Assistant:**
```text
Please review your return request:
- Order: ORD-10001
- Item: Stride Air running shoes (UK 9), Rs 3,499
- Reason: size or fit issue
- Resolution: Exchange for UK 10 (no fee) [RP-5.3]
- Pickup: Mon 14 Dec 2026
Shall I submit it? (yes / no, or tell me what to change)
```

**[3] User:** actually make it Friday instead  
*NLU: intent=inform entities={'pickup_date': '2026-12-18'} · acts=correction, pickup_rechecked, confirm_summary · 0.076 ms*

**Assistant:**
```text
Updated the pickup date: Mon 14 Dec 2026 -> Fri 18 Dec 2026.

I re-checked courier capacity: Fri 18 Dec 2026 is available.

Please review your return request:
- Order: ORD-10001
- Item: Stride Air running shoes (UK 9), Rs 3,499
- Reason: size or fit issue
- Resolution: Exchange for UK 10 (no fee) [RP-5.3]
- Pickup: Fri 18 Dec 2026
Shall I submit it? (yes / no, or tell me what to change)
```

**[4] User:** actually I'd prefer a refund  
*NLU: intent=start_return entities={'resolution': 'refund'} · acts=correction, quote_changed, confirm_summary · 0.069 ms*

**Assistant:**
```text
Updated the resolution: Exchange -> Refund.

I re-checked the policy: the refund amount is Rs 3,450 (fee Rs 49) [RP-6].

Please review your return request:
- Order: ORD-10001
- Item: Stride Air running shoes (UK 9), Rs 3,499
- Reason: size or fit issue
- Resolution: Refund of Rs 3,450 (item price Rs 3,499 minus Rs 49 pickup fee [RP-6]) to your original payment method, 5-7 business days after pickup [RP-5.1]
- Pickup: Fri 18 Dec 2026
Shall I submit it? (yes / no, or tell me what to change)
```

**[5] User:** hmm, they are actually defective  
*NLU: intent=inform entities={'reason': 'defective'} · acts=correction, eligible, quote_changed, confirm_summary · 0.067 ms*

**Assistant:**
```text
Updated the reason: size or fit issue -> defective / not working.

I re-checked eligibility for the new reason: the Stride Air running shoes can be returned for 'defective / not working'. It was delivered 6 days ago, inside the 30-day window [RP-1].

I re-checked the policy: the refund amount changes from Rs 3,450 to Rs 3,499 (fee Rs 49 -> Rs 0) [RP-6].

Please review your return request:
- Order: ORD-10001
- Item: Stride Air running shoes (UK 9), Rs 3,499
- Reason: defective / not working
- Resolution: Refund of Rs 3,499 to your original payment method, 5-7 business days after pickup [RP-5.1]
- Pickup: Fri 18 Dec 2026
Shall I submit it? (yes / no, or tell me what to change)
```

**[6] User:** yes  
*NLU: intent=affirm entities={} · acts=return_created · 0.051 ms*

**Assistant:**
```text
Done: your return is booked. Return ID: RET-500002 (status: pickup scheduled).
- Order: ORD-10001
- Item: Stride Air running shoes (UK 9), Rs 3,499
- Reason: defective / not working
- Resolution: Refund of Rs 3,499 to your original payment method, 5-7 business days after pickup [RP-5.1]
- Pickup: Fri 18 Dec 2026
Please pack the item with its tags and original packaging; the courier checks it at pickup [RP-8]. You can ask me for the status of RET-500002 at any time.
```

**Backend record created:** `{'return_id': 'RET-500002', 'order_id': 'ORD-10001', 'item_id': 'ORD-10001-1', 'item_name': 'Stride Air running shoes', 'reason': 'defective', 'resolution': 'refund', 'exchange_variant': None, 'pickup_date': '2026-12-18', 'refund_amount': 3499, 'fee': 0, 'status': 'pickup_scheduled', 'created_on': '2026-12-11'}`
