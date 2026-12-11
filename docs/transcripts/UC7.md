## UC7: Return status lookup, then an exchange where the requested size is out of stock

**Goal:** Customer checks an existing return, then exchanges a shirt; size M is out of stock so they pick XL  
**Prior context:** New session. RET-500001 exists; ORD-10008 shirt size L, size M stock 0, XL stock 2.  
**Result:** PASS (10/10 checks)

**[1] User:** What's the status of RET-500001?  
*NLU: intent=track_return entities={'return_id': 'RET-500001'} · acts=return_status · 0.055 ms*

**Assistant:**
```text
Return RET-500001 for the ChefPro kitchen knife set (order ORD-10010): status 'pickup scheduled', resolution refund, pickup on Sat 12 Dec 2026.
```

**[2] User:** I also want to exchange the formal shirt from ORD-10008, it's too tight. Size M please  
*NLU: intent=start_return entities={'order_id': 'ORD-10008', 'reason': 'size_fit', 'resolution': 'exchange', 'size': 'M'} · acts=order_found, eligible, out_of_stock · 0.137 ms*

**Assistant:**
```text
I found order ORD-10008: Slim-fit formal shirt (L), delivered on Thu 10 Dec 2026.

Good news: the Slim-fit formal shirt can be returned for 'size or fit issue'. It was delivered 1 day ago, inside the 30-day window [RP-1].

Size M is out of stock [RP-5.3]. Sizes in stock: S, XL. Which would you like?
```

**[3] User:** XL then  
*NLU: intent=inform entities={'size': 'XL'} · acts=exchange_variant_ok, ask_pickup_date · 0.058 ms*

**Assistant:**
```text
Size XL is in stock.

When should the courier pick it up? The next available days are:
1. Sat 12 Dec 2026
2. Mon 14 Dec 2026
3. Wed 16 Dec 2026
(Or name another day within the next week; no pickups on Sundays [RP-7].)
```

**[4] User:** Saturday  
*NLU: intent=inform entities={'pickup_date': '2026-12-12'} · acts=confirm_summary · 0.046 ms*

**Assistant:**
```text
Please review your return request:
- Order: ORD-10008
- Item: Slim-fit formal shirt (L), Rs 1,299
- Reason: size or fit issue
- Resolution: Exchange for XL (no fee) [RP-5.3]
- Pickup: Sat 12 Dec 2026
Shall I submit it? (yes / no, or tell me what to change)
```

**[5] User:** yes  
*NLU: intent=affirm entities={} · acts=return_created · 0.049 ms*

**Assistant:**
```text
Done: your return is booked. Return ID: RET-500002 (status: pickup scheduled).
- Order: ORD-10008
- Item: Slim-fit formal shirt (L), Rs 1,299
- Reason: size or fit issue
- Resolution: Exchange for XL (no fee) [RP-5.3]
- Pickup: Sat 12 Dec 2026
Please pack the item with its tags and original packaging; the courier checks it at pickup [RP-8]. You can ask me for the status of RET-500002 at any time.
```

**Backend record created:** `{'return_id': 'RET-500002', 'order_id': 'ORD-10008', 'item_id': 'ORD-10008-1', 'item_name': 'Slim-fit formal shirt', 'reason': 'size_fit', 'resolution': 'exchange', 'exchange_variant': 'XL', 'pickup_date': '2026-12-12', 'refund_amount': 0, 'fee': 0, 'status': 'pickup_scheduled', 'created_on': '2026-12-11'}`
