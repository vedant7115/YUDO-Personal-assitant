"""
Retrieval evaluation set: 6 synthetic personal documents (no real person's
data) and 24 questions. Each question names the document that answers it and
an exact phrase that the correct chunk contains, plus the value a grounded
answer must include.

Used by scripts/eval_retrieval.py. Documents are long enough to split into
several chunks, so "the right document" is not enough: the right CHUNK must
be retrieved.
"""

FILLER = ("This section contains general terms that apply to the whole document and are repeated "
          "for completeness. Both parties have read and understood them. ")


def _pad(text: str, times: int = 4) -> str:
    return (FILLER * times) + "\n\n" + text + "\n\n" + (FILLER * times)


DOCUMENTS = {
    "rental_agreement.txt": "\n\n".join([
        _pad("RENTAL AGREEMENT between landlord Mr. Arvind Rao and tenant Ms. Kavya Iyer for Flat 302, "
             "Lotus Residency, Indore."),
        _pad("RENT. The monthly rent is Rs 14,500, payable on or before the 5th of every month by bank transfer."),
        _pad("SECURITY DEPOSIT. The tenant has paid a refundable security deposit of Rs 43,500, "
             "returned within 30 days of handing back the keys."),
        _pad("NOTICE PERIOD. Either party may end this agreement with a written notice period of two months."),
        _pad("LOCK-IN. There is a lock-in period of 11 months from 1 July 2026 during which the tenant cannot leave."),
    ]),
    "health_insurance.txt": "\n\n".join([
        _pad("HEALTH INSURANCE POLICY number HX-77120-PL issued by Suraksha General Insurance."),
        _pad("SUM INSURED. The sum insured is Rs 5,00,000 per policy year for the family floater."),
        _pad("CLAIMS. Reimbursement claims must be filed within 30 days of discharge from hospital."),
        _pad("WAITING PERIOD. Pre-existing diseases are covered only after a waiting period of 3 years."),
        _pad("ROOM RENT. Room rent is capped at 1% of the sum insured per day."),
    ]),
    "resume.md": "\n\n".join([
        _pad("RESUME of Kavya Iyer, B.Tech Computer Science, CGPA 8.4, graduating 2026."),
        _pad("SKILLS: Java, Python, SQL, React, FastAPI and PostgreSQL."),
        _pad("PROJECT: Built a Kafka-based order tracking service handling 2,000 events per second."),
        _pad("INTERNSHIP: Software intern at Finlytics from May 2025 to July 2025, built REST APIs in Spring Boot."),
    ]),
    "gym_plan.md": "\n\n".join([
        _pad("GYM PLAN for November. Monday is chest and triceps."),
        _pad("Wednesday is back and biceps with deadlifts at 60 kg."),
        _pad("Friday is legs: squats 5 sets of 5 and lunges."),
        _pad("DIET: protein target is 110 grams a day; no sugar on weekdays."),
    ]),
    "trip_itinerary.txt": "\n\n".join([
        _pad("TRIP to Manali from 20 December to 26 December 2026."),
        _pad("TRAIN: Shatabdi Express coach C4 seat 37 departs Delhi at 6:40 am."),
        _pad("HOTEL: Snow Valley Resort, booking reference SVR-55821, check-in at 1 pm."),
        _pad("BUDGET: total trip budget is Rs 32,000 including the paragliding slot."),
    ]),
    "salary_slip.txt": "\n\n".join([
        _pad("SALARY SLIP for October 2026, employee ID FN-2291, Finlytics Pvt Ltd."),
        _pad("BASIC PAY is Rs 38,000 and HRA is Rs 15,200."),
        _pad("DEDUCTIONS: provident fund Rs 4,560 and professional tax Rs 200."),
        _pad("NET PAY credited on 31 October 2026 is Rs 52,440."),
    ]),
}

# (question, document, phrase the right chunk contains, value a grounded answer must include)
QUESTIONS = [
    ("How much rent do I pay each month?", "rental_agreement.txt", "monthly rent is Rs 14,500", "14,500"),
    ("What is my security deposit for the flat?", "rental_agreement.txt", "security deposit of Rs 43,500", "43,500"),
    ("What is the notice period to leave my flat?", "rental_agreement.txt", "notice period of two months", "two months"),
    ("When does my lock-in period start?", "rental_agreement.txt", "lock-in period of 11 months", "1 July 2026"),
    ("Who is my landlord?", "rental_agreement.txt", "landlord Mr. Arvind Rao", "Arvind Rao"),
    ("What is my health insurance policy number?", "health_insurance.txt", "HX-77120-PL", "HX-77120-PL"),
    ("How much is my health cover?", "health_insurance.txt", "sum insured is Rs 5,00,000", "5,00,000"),
    ("What is the deadline to file an insurance claim?", "health_insurance.txt", "within 30 days of discharge", "30 days"),
    ("How long before pre-existing diseases are covered?", "health_insurance.txt", "waiting period of 3 years", "3 years"),
    ("Is there a room rent limit in my insurance?", "health_insurance.txt", "capped at 1% of the sum insured", "1%"),
    ("What is my CGPA?", "resume.md", "CGPA 8.4", "8.4"),
    ("Which programming languages are on my resume?", "resume.md", "SKILLS: Java, Python", "Java"),
    ("What did I build with Kafka?", "resume.md", "Kafka-based order tracking service", "order tracking"),
    ("Where did I do my internship?", "resume.md", "Software intern at Finlytics", "Finlytics"),
    ("What do I train on Wednesday?", "gym_plan.md", "Wednesday is back and biceps", "back"),
    ("How heavy are my deadlifts?", "gym_plan.md", "deadlifts at 60 kg", "60 kg"),
    ("What is my daily protein target?", "gym_plan.md", "protein target is 110 grams", "110"),
    ("What is my train seat for the Manali trip?", "trip_itinerary.txt", "coach C4 seat 37", "37"),
    ("What is my hotel booking reference?", "trip_itinerary.txt", "SVR-55821", "SVR-55821"),
    ("What is the budget for the Manali trip?", "trip_itinerary.txt", "budget is Rs 32,000", "32,000"),
    ("When does my train leave Delhi?", "trip_itinerary.txt", "departs Delhi at 6:40 am", "6:40"),
    ("What was my net pay in October?", "salary_slip.txt", "NET PAY credited on 31 October 2026 is Rs 52,440", "52,440"),
    ("How much provident fund was deducted?", "salary_slip.txt", "provident fund Rs 4,560", "4,560"),
    ("What is my employee ID?", "salary_slip.txt", "employee ID FN-2291", "FN-2291"),
]
