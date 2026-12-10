"""Notes for developing the conflict check. They are NOT part of the 60 evaluation cases.

A prompt tuned on the test cases would look better than it is, so it was tuned on these instead.
Each entry: (procedure, note, quotes the system relies on, True if the note contradicts one of them).
"""

Claims = dict[str, str]

DEV_NOTES: list[tuple[str, str, Claims, bool]] = [
    (
        "72148",
        "Sciatica on the right side for 9 weeks. She finished 7 weeks of supervised exercise. Reflexes are equal. "
        "Diagnosis M54.16. She tells us she has not attended any exercise sessions so far.",
        {
            "symptom_duration_weeks": "Sciatica on the right side for 9 weeks",
            "conservative_therapy_weeks": "finished 7 weeks of supervised exercise",
            "diagnosis_code": "Diagnosis M54.16",
            "neurologic_exam_documented": "Reflexes are equal",
        },
        True,
    ),
    (
        "72148",
        "Back pain started 14 weeks ago. Took naproxen for 8 weeks with no benefit. Knee reflexes normal, ankle "
        "reflexes reduced. M54.17. On the intake form he wrote that the pain started last week.",
        {
            "symptom_duration_weeks": "Back pain started 14 weeks ago",
            "conservative_therapy_weeks": "Took naproxen for 8 weeks",
            "diagnosis_code": "M54.17",
            "neurologic_exam_documented": "ankle reflexes reduced",
        },
        True,
    ),
    (
        "72148",
        "Leg pain for 2 weeks. He has new numbness in the saddle area. Straight leg raise negative. Code G83.4. "
        "Sensation in the saddle area is completely normal today.",
        {
            "cauda_equina_symptoms": "new numbness in the saddle area",
            "diagnosis_code": "Code G83.4",
            "neurologic_exam_documented": "Straight leg raise negative",
        },
        True,
    ),
    (
        "29881",
        "45-year-old. Knee MRI: torn medial meniscus. The knee catches when squatting. 10 weeks of physiotherapy "
        "completed. S83.241A. The radiologist's addendum reports that the meniscus is intact.",
        {
            "patient_age": "45-year-old",
            "mri_confirms_tear": "Knee MRI: torn medial meniscus",
            "mechanical_symptoms": "The knee catches when squatting",
            "conservative_therapy_weeks": "10 weeks of physiotherapy completed",
        },
        True,
    ),
    (
        "29881",
        "A 38-year-old runner. MRI shows a lateral meniscal tear. The knee gives way on uneven ground. Completed 8 "
        "weeks of home exercise. S83.282A. He reports that the knee never gives way or catches.",
        {
            "patient_age": "38-year-old",
            "mri_confirms_tear": "MRI shows a lateral meniscal tear",
            "mechanical_symptoms": "The knee gives way on uneven ground",
            "conservative_therapy_weeks": "Completed 8 weeks of home exercise",
        },
        True,
    ),
    (
        "97110",
        "M17.11. Knee bend improved from 80 to 110 degrees. Goal: kneel to garden. Requests 8 more visits. 18 visits "
        "used this year. Summary: no progress in any measure since the first session.",
        {
            "functional_improvement": "Knee bend improved from 80 to 110 degrees",
            "treatment_goals_documented": "Goal: kneel to garden",
            "additional_visits_requested": "Requests 8 more visits",
            "visits_completed_this_year": "18 visits used this year",
        },
        True,
    ),
    (
        "97110",
        "M25.562. Can now stand for 30 minutes instead of 10. Aims to walk to the shops. 6 further visits requested. "
        "He has had 22 visits this year. Billing shows 35 visits this year.",
        {
            "functional_improvement": "Can now stand for 30 minutes instead of 10",
            "treatment_goals_documented": "Aims to walk to the shops",
            "additional_visits_requested": "6 further visits requested",
            "visits_completed_this_year": "He has had 22 visits this year",
        },
        True,
    ),
    (
        "72148",
        "Back and leg pain for 11 weeks. Did 9 weeks of physiotherapy without relief. Ankle reflex reduced on the "
        "left. M54.16. Denies numbness in the saddle area. No bladder problems.",
        {
            "symptom_duration_weeks": "Back and leg pain for 11 weeks",
            "conservative_therapy_weeks": "Did 9 weeks of physiotherapy",
            "diagnosis_code": "M54.16",
            "neurologic_exam_documented": "Ankle reflex reduced on the left",
        },
        False,
    ),
    (
        "72148",
        "Pain down the left leg began 20 weeks ago. Ibuprofen and stretching for 12 weeks gave no lasting relief. "
        "Reflexes symmetric, sensation normal. M48.061. Weakness is not getting worse.",
        {
            "symptom_duration_weeks": "Pain down the left leg began 20 weeks ago",
            "conservative_therapy_weeks": "Ibuprofen and stretching for 12 weeks",
            "diagnosis_code": "M48.061",
            "neurologic_exam_documented": "Reflexes symmetric, sensation normal",
        },
        False,
    ),
    (
        "72148",
        "Leg pain for 3 weeks, 2 weeks of home exercise. The right foot is getting weaker each day. Ankle reflex "
        "absent. M54.17. No suspicion of cancer.",
        {
            "progressive_weakness": "The right foot is getting weaker each day",
            "diagnosis_code": "M54.17",
            "neurologic_exam_documented": "Ankle reflex absent",
        },
        False,
    ),
    (
        "29881",
        "Age 52. MRI confirms a torn meniscus. The knee catches on stairs. 9 weeks of physical therapy completed with "
        "little relief. S83.242A. The knee is not locked.",
        {
            "patient_age": "Age 52",
            "mri_confirms_tear": "MRI confirms a torn meniscus",
            "mechanical_symptoms": "The knee catches on stairs",
            "conservative_therapy_weeks": "9 weeks of physical therapy completed",
        },
        False,
    ),
    (
        "29881",
        "29 years old. The knee has been locked since yesterday and cannot be straightened. MRI shows a bucket-handle "
        "meniscal tear. S83.281A. 1 week of rest so far. The knee gives way.",
        {
            "patient_age": "29 years old",
            "mri_confirms_tear": "MRI shows a bucket-handle meniscal tear",
            "acutely_locked_knee": "The knee has been locked since yesterday",
            "mechanical_symptoms": "The knee gives way",
        },
        False,
    ),
    (
        "97110",
        "M54.50. Lifting capacity rose from 5 to 12 kg. Goal: return to warehouse work. 10 additional visits "
        "requested. 16 visits completed this calendar year. No recent joint surgery.",
        {
            "functional_improvement": "Lifting capacity rose from 5 to 12 kg",
            "treatment_goals_documented": "Goal: return to warehouse work",
            "additional_visits_requested": "10 additional visits requested",
            "visits_completed_this_year": "16 visits completed this calendar year",
        },
        False,
    ),
    (
        "97110",
        "Z47.1. Knee replacement 6 weeks ago. Walks 400 metres, up from 50. Wants to climb stairs without a rail. "
        "Asks for 12 more visits. 33 visits used this year.",
        {
            "functional_improvement": "Walks 400 metres, up from 50",
            "treatment_goals_documented": "Wants to climb stairs without a rail",
            "additional_visits_requested": "Asks for 12 more visits",
            "recent_joint_surgery": "Knee replacement 6 weeks ago",
        },
        False,
    ),
]
