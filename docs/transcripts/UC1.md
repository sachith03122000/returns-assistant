## UC1: Several details in one message, refund with pickup fee

**Goal:** Return the running shoes from ORD-10001 for a size issue and get a refund  
**Prior context:** New session. ORD-10001 (shoes, UK 9, Rs 3,499) delivered 6 days ago.  
**Result:** PASS (14/14 checks)

**[1] User:** I want to return the running shoes from order ORD-10001, they're too small. I'd like a refund.  
*NLU: intent=start_return entities={'order_id': 'ORD-10001', 'reason': 'size_fit', 'resolution': 'refund'} · acts=order_found, eligible, ask_pickup_date · 1.925 ms*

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

**[2] User:** Monday works  
*NLU: intent=inform entities={'pickup_date': '2026-12-14'} · acts=confirm_summary · 0.341 ms*

**Assistant:**
```text
Please review your return request:
- Order: ORD-10001
- Item: Stride Air running shoes (UK 9), Rs 3,499
- Reason: size or fit issue
- Resolution: Refund of Rs 3,450 (item price Rs 3,499 minus Rs 49 pickup fee [RP-6]) to your original payment method, 5-7 business days after pickup [RP-5.1]
- Pickup: Mon 14 Dec 2026
Shall I submit it? (yes / no, or tell me what to change)
```

**[3] User:** yes  
*NLU: intent=affirm entities={} · acts=return_created · 0.07 ms*

**Assistant:**
```text
Done: your return is booked. Return ID: RET-500002 (status: pickup scheduled).
- Order: ORD-10001
- Item: Stride Air running shoes (UK 9), Rs 3,499
- Reason: size or fit issue
- Resolution: Refund of Rs 3,450 (item price Rs 3,499 minus Rs 49 pickup fee [RP-6]) to your original payment method, 5-7 business days after pickup [RP-5.1]
- Pickup: Mon 14 Dec 2026
Please pack the item with its tags and original packaging; the courier checks it at pickup [RP-8]. You can ask me for the status of RET-500002 at any time.
```

**Backend record created:** `{'return_id': 'RET-500002', 'order_id': 'ORD-10001', 'item_id': 'ORD-10001-1', 'item_name': 'Stride Air running shoes', 'reason': 'size_fit', 'resolution': 'refund', 'exchange_variant': None, 'pickup_date': '2026-12-14', 'refund_amount': 3450, 'fee': 49, 'status': 'pickup_scheduled', 'created_on': '2026-12-11'}`
