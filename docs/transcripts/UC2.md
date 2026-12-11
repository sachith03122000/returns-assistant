## UC2: Multi-turn: lookup by phone, order and item disambiguation, exchange

**Goal:** Customer without an order ID returns faulty headphones for a replacement  
**Prior context:** New session. Phone 9000000001 has two orders; ORD-10002 has two items.  
**Result:** PASS (16/16 checks)

**[1] User:** Hi  
*NLU: intent=greet entities={} · acts=greet · 0.076 ms*

**Assistant:**
```text
Hi! I'm the Kartly returns assistant. I can start a return, refund or exchange, check a return's status, or answer questions about the returns policy. What would you like to return?
```

**[2] User:** I need to return something but I don't have my order number  
*NLU: intent=start_return entities={} · acts=ask_phone · 0.082 ms*

**Assistant:**
```text
No problem. What's the mobile number registered on your account?
```

**[3] User:** 9000000001  
*NLU: intent=inform entities={'phone': '9000000001'} · acts=choose_order · 0.289 ms*

**Assistant:**
```text
I found more than one order on that number. Which one is it?
1. ORD-10002 (ordered Fri 04 Dec 2026): SoundWave X2 wireless headphones, Classic cotton crew-neck T-shirt
2. ORD-10001 (ordered Tue 01 Dec 2026): Stride Air running shoes
```

**[4] User:** the first one  
*NLU: intent=unknown entities={} · acts=order_found, choose_item · 0.169 ms*

**Assistant:**
```text
I found order ORD-10002: SoundWave X2 wireless headphones (Black), Classic cotton crew-neck T-shirt (M), delivered on Tue 08 Dec 2026.

Which item would you like to return?
1. SoundWave X2 wireless headphones (Black), Rs 2,999
2. Classic cotton crew-neck T-shirt (M), Rs 699
```

**[5] User:** the headphones  
*NLU: intent=unknown entities={} · acts=ask_reason · 0.06 ms*

**Assistant:**
```text
What's the reason for returning the SoundWave X2 wireless headphones?
1. damaged on arrival
2. defective / not working
3. wrong item delivered
4. size or fit issue
5. not as described
6. changed my mind
```

**[6] User:** they stopped working  
*NLU: intent=inform entities={'reason': 'defective'} · acts=eligible, ask_resolution · 0.074 ms*

**Assistant:**
```text
Good news: the SoundWave X2 wireless headphones can be returned for 'defective / not working'. It was delivered 3 days ago, inside the 10-day window [RP-1].

How would you like this resolved?
1. Refund: Rs 2,999, 5-7 business days after pickup [RP-5.1]
2. Exchange: no fee, replacement dispatched within 2 business days of pickup [RP-5.3]
3. Store credit: Rs 2,999, within 24 hours of pickup [RP-5.2]
```

**[7] User:** exchange please  
*NLU: intent=start_return entities={'resolution': 'exchange'} · acts=ask_pickup_date · 0.087 ms*

**Assistant:**
```text
When should the courier pick it up? The next available days are:
1. Sat 12 Dec 2026
2. Mon 14 Dec 2026
3. Wed 16 Dec 2026
(Or name another day within the next week; no pickups on Sundays [RP-7].)
```

**[8] User:** 2  
*NLU: intent=unknown entities={'pickup_date': '2026-12-14'} · acts=confirm_summary · 0.073 ms*

**Assistant:**
```text
Please review your return request:
- Order: ORD-10002
- Item: SoundWave X2 wireless headphones (Black), Rs 2,999
- Reason: defective / not working
- Resolution: Exchange for Black (no fee) [RP-5.3]
- Pickup: Mon 14 Dec 2026
Shall I submit it? (yes / no, or tell me what to change)
```

**[9] User:** yes  
*NLU: intent=affirm entities={} · acts=return_created · 0.074 ms*

**Assistant:**
```text
Done: your return is booked. Return ID: RET-500002 (status: pickup scheduled).
- Order: ORD-10002
- Item: SoundWave X2 wireless headphones (Black), Rs 2,999
- Reason: defective / not working
- Resolution: Exchange for Black (no fee) [RP-5.3]
- Pickup: Mon 14 Dec 2026
Please pack the item with its tags and original packaging; the courier checks it at pickup [RP-8]. You can ask me for the status of RET-500002 at any time.
```

**Backend record created:** `{'return_id': 'RET-500002', 'order_id': 'ORD-10002', 'item_id': 'ORD-10002-1', 'item_name': 'SoundWave X2 wireless headphones', 'reason': 'defective', 'resolution': 'exchange', 'exchange_variant': 'Black', 'pickup_date': '2026-12-14', 'refund_amount': 0, 'fee': 0, 'status': 'pickup_scheduled', 'created_on': '2026-12-11'}`
