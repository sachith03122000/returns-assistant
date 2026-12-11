## UC4: Policy questions answered from the policy document with citations

**Goal:** Customer asks about the return window, fees and Sunday pickups before starting a return  
**Prior context:** New session. No order context needed.  
**Result:** PASS (7/7 checks)

**[1] User:** How long do I have to return headphones?  
*NLU: intent=policy_question entities={} · acts=policy_answer · 0.129 ms*

**Assistant:**
```text
From our returns policy, Return window [RP-1]: Items can be returned within a fixed number of days from the delivery date. Apparel and footwear: 30 days. Home, kitchen and sports items: 15 days. Electronics: 10 days. Any other category: 30 days. The window is counted in calendar days from the delivery date shown on the order. Requests made after the window closes cannot be accepted by the returns assistant.
```

**[2] User:** Is there a fee if I return shoes because they don't fit?  
*NLU: intent=policy_question entities={'reason': 'size_fit'} · acts=policy_answer · 0.095 ms*

**Assistant:**
```text
From our returns policy, Size and fit [RP-4.3]: Size or fit returns apply only to apparel, footwear and innerwear. Other categories cannot use this reason.

Also relevant, Fees [RP-6]: A reverse-pickup fee of Rs 49 is deducted from the refund when the reason is change of mind or size or fit issue and the customer chooses a refund. There is no fee for exchanges, for store credit, or when the item is damaged, defective, the wrong item, or not as described.
```

**[3] User:** Do you pick up on Sundays?  
*NLU: intent=policy_question entities={} · acts=policy_answer · 0.201 ms*

**Assistant:**
```text
From our returns policy, Pickup scheduling [RP-7]: Pickups can be scheduled from the next day up to 7 days ahead. Pickups do not run on Sundays. Each day has limited pickup capacity; if a day is full, the customer must choose another day.
```

**[4] User:** Can I pay my electricity bill here?  
*NLU: intent=policy_question entities={} · acts=policy_no_answer · 0.17 ms*

**Assistant:**
```text
I couldn't find that in the returns policy, so I won't guess. Kartly customer support can answer questions outside the returns policy [RP-9].
```

**Backend record created:** none
