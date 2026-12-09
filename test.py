from entity_extraction.entity_extract_prg import get_expense_payload

payload = get_expense_payload("Paid 450 for biryani with ramya using sbi upi today")
print(payload)