## UC6: Failures: out of scope, unknown order, invalid ID, service outage

**Goal:** Assistant stays honest when lookups fail and when the returns service is down  
**Prior context:** New session. ORD-99999 does not exist; the mock returns service is down for ORD-10009.  
**Result:** PASS (7/7 checks)

**[1] User:** Can you cancel my order?  
*NLU: intent=out_of_scope entities={} · acts=out_of_scope · 0.043 ms*

**Assistant:**
```text
Sorry, I can only help with returns, refunds and exchanges (and questions about the returns policy). For order cancellations, delivery tracking, address changes or payment problems, please contact Kartly customer support [RP-9].
```

**[2] User:** return ORD-99999  
*NLU: intent=start_return entities={'order_id': 'ORD-99999'} · acts=order_not_found, ask_order_id · 0.044 ms*

**Assistant:**
```text
I couldn't find an order with ID ORD-99999. Please check the ID, or give me your registered mobile number instead.

Please tell me the order ID (it looks like ORD-10001).
```

**[3] User:** ORD-123  
*NLU: intent=inform entities={} · acts=invalid_order_id, ask_order_id · 0.069 ms*

**Assistant:**
```text
'ORD-123' doesn't look like a valid order ID. Order IDs look like ORD-10001 (ORD- followed by 5 digits).

Please tell me the order ID (it looks like ORD-10001).
```

**[4] User:** ORD-10009 I don't like the yoga mat  
*NLU: intent=inform entities={'order_id': 'ORD-10009', 'reason': 'changed_mind'} · acts=order_found, eligible, ask_resolution · 0.083 ms*

**Assistant:**
```text
I found order ORD-10009: Grip yoga mat (Green), delivered on Mon 07 Dec 2026.

Good news: the Grip yoga mat can be returned for 'changed my mind'. It was delivered 4 days ago, inside the 15-day window [RP-1].

How would you like this resolved?
1. Refund: Rs 850, after a Rs 49 pickup fee [RP-6], 5-7 business days after pickup [RP-5.1]
2. Store credit: Rs 899, within 24 hours of pickup [RP-5.2]
```

**[5] User:** store credit  
*NLU: intent=inform entities={'resolution': 'store_credit'} · acts=ask_pickup_date · 0.061 ms*

**Assistant:**
```text
When should the courier pick it up? The next available days are:
1. Sat 12 Dec 2026
2. Mon 14 Dec 2026
3. Wed 16 Dec 2026
(Or name another day within the next week; no pickups on Sundays [RP-7].)
```

**[6] User:** tomorrow  
*NLU: intent=inform entities={'pickup_date': '2026-12-12'} · acts=confirm_summary · 0.05 ms*

**Assistant:**
```text
Please review your return request:
- Order: ORD-10009
- Item: Grip yoga mat (Green), Rs 899
- Reason: changed my mind
- Resolution: Store credit of Rs 899 to your Kartly wallet, within 24 hours of pickup [RP-5.2]
- Pickup: Sat 12 Dec 2026
Shall I submit it? (yes / no, or tell me what to change)
```

**[7] User:** yes  
*NLU: intent=affirm entities={} · acts=service_error · 0.042 ms*

**Assistant:**
```text
I couldn't create the return: the returns system is unavailable right now. Nothing has been booked and no return ID was issued. Say 'retry' to try again, or try later.
```

**[8] User:** retry  
*NLU: intent=unknown entities={} · acts=service_error · 0.043 ms*

**Assistant:**
```text
I couldn't create the return: the returns system is unavailable right now. Nothing has been booked and no return ID was issued. Say 'retry' to try again, or try later.
```

**Backend record created:** none
