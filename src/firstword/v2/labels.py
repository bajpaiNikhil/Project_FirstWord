"""The 33 categories, the 4 kinds, the 10 actions, how CLINC intents map onto them, and the first lines.
31 categories follow the v2 handover. `my_account` and `urgent` are added for the CLINC side."""
KINDS = ["greeting", "follow_up", "unclear", "topic"]
ACTIONS = ["find", "explain", "create", "edit", "summarize", "fix", "suggest", "solve", "do", "none"]

# category -> (line with a topic, line without one)
LINES = {
 "general": ("One moment…", "One moment…"),
 "coding": ("Working on {t}…", "Let me look at the code…"),
 "math_reasoning": ("Working out {t}…", "Let me work that out…"),
 "concepts": ("Breaking down {t}…", "Let me break that down…"),
 "writing": ("Polishing {t}…", "Let me work on the wording…"),
 "email_messages": ("Drafting your message about {t}…", "Drafting your message…"),
 "file_analysis": ("Reading through {t}…", "Let me read through that…"),
 "creative": ("Getting creative with {t}…", "Let me think of something creative…"),
 "ideas": ("Gathering ideas for {t}…", "Gathering a few ideas…"),
 "planning": ("Putting together {t}…", "Let me plan that out…"),
 "travel": ("Looking into {t}…", "Looking into your travel question…"),
 "health": ("Looking into {t}…", "Let me look into that carefully…"),
 "personal_finance": ("Looking at the numbers for {t}…", "Let me look at the numbers…"),
 "business_tax": ("Checking the details on {t}…", "Checking the business details…"),
 "legal": ("Looking into {t}…", "Let me look into the legal side…"),
 "career": ("Thinking through {t}…", "Let me think about your career question…"),
 "study": ("Getting {t} ready…", "Let me help you study…"),
 "shopping": ("Comparing options for {t}…", "Comparing a few options…"),
 "latest_info": ("Checking the latest on {t}…", "Checking the latest…"),
 "food": ("Looking up {t}…", "Let me find something tasty…"),
 "personal_support": ("I hear you. Let me think about this…", "I hear you. Let me think about this…"),
 "data_sheets": ("Setting up {t}…", "Let me work on the sheet…"),
 "language": ("Finding the right words for {t}…", "Finding the right words…"),
 "entertainment": ("Looking up {t}…", "Let me look that up…"),
 "tech_help": ("Looking into {t}…", "Let me help you sort that out…"),
 "image_generation": ("Picturing {t}…", "Picturing it now…"),
 "document_generation": ("Putting together {t}…", "Putting the document together…"),
 "society": ("Looking at {t} from a few sides…", "Let me look at this from a few sides…"),
 "spirituality": ("Looking into {t}…", "Let me look into that…"),
 "sports": ("Looking into {t}…", "Let me look into the sport…"),
 "farming": ("Looking into {t}…", "Let me look into the farming side…"),
 "my_account": ("Checking {t}…", "Let me check your details…"),
 "urgent": ("That sounds urgent. Let me help you right away.", "That sounds urgent. Let me help you right away."),
}
CATEGORIES = list(LINES); INDEX = {c: i for i, c in enumerate(CATEGORIES)}
GREETING_LINE = "Hi! How can I help?"
UNSURE_LINE = "Looking into {t}…"               # the category is not clear, but the topic is
UNCLEAR_LINE = "Sure. Tell me a little more…"

_CLINC = {
 "my_account": "balance bill_balance bill_due credit_limit credit_limit_change credit_score rewards_balance redeem_rewards min_payment transactions spending_history expiration_date routing user_name pto_balance pto_used pto_request pto_request_status payday income w2 direct_deposit order_checks order_status application_status flight_status new_card replacement_card_duration damaged_card pin_change confirm_reservation cancel_reservation transfer pay_bill rollover_401k insurance insurance_change last_maintenance meeting_schedule",
 "urgent": "report_fraud report_lost_card freeze_account account_blocked card_declined",
 "personal_finance": "interest_rate apr international_fees improve_credit_score", "business_tax": "taxes",
 "travel": "travel_alert travel_notification carry_on international_visa plug_type lost_luggage travel_suggestion book_flight book_hotel car_rental uber directions distance traffic",
 "food": "restaurant_suggestion restaurant_reviews accept_reservations restaurant_reservation meal_suggestion recipe ingredients_list ingredient_substitution cook_time food_last how_busy",
 "health": "vaccines calories nutrition_info",
 "planning": "reminder reminder_update todo_list todo_list_update shopping_list shopping_list_update calendar calendar_update schedule_meeting alarm timer schedule_maintenance",
 "tech_help": "find_phone sync_device reset_settings smart_home change_volume", "language": "translate definition spelling",
 "math_reasoning": "calculator measurement_conversion", "latest_info": "weather exchange_rate",
 "entertainment": "play_music next_song update_playlist what_song", "creative": "tell_joke",
 "general": "greeting goodbye thank_you yes no maybe cancel repeat are_you_a_bot what_can_i_ask_you what_is_your_name who_do_you_work_for who_made_you how_old_are_you where_are_you_from do_you_have_pets what_are_your_hobbies meaning_of_life",
}
CLINC_TO_CATEGORY = {i: c for c, s in _CLINC.items() for i in s.split()}   # everything else, including `oos`, is left out
CLINC_KIND = {**{i: "greeting" for i in "greeting goodbye thank_you".split()}, **{i: "vague" for i in "yes no maybe cancel repeat".split()}}
