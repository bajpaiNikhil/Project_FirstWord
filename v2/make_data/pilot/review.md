# Firstword v2 synthetic pilot — 100 rows for review

- Generated: 2026-12-26T15:20:36Z
- Teacher model: `openai/DeepSeek-V4.1-Flash-1214`
- Rubric: `v2-synth-pilot-2026-12-26`
- Accepted rows: 100 / 100
- Attempts: 115 (rejected: 15)
- Rounds: 6
- Blind votes per row: 2
- Target-matched rows: 69 / 100
- Re-bucketed rows (target mismatch kept and flagged per strategy §7): 31
- Rows needing review: 38

All rows below passed deterministic validators, blind action consensus (two independent passes), exam-leak checks and duplicate checks. Per strategy §7, rows whose stable blind label differs from the target slot are re-bucketed and flagged in the Target / flags column. Rejected attempts are in `rejected.jsonl`; machine-readable accepted rows are in `synthetic_100.jsonl`.

## Review checklist

- [ ] Is the message natural and human-like for the persona/style?
- [ ] Does the action label match what the person asks for?
- [ ] Are category and kind sensible? For follow-ups, check `chat_category` against `previous`.
- [ ] Is the topic span copied exactly from the message (typos included, no request verb)?
- [ ] Does Hinglish read like real Hindi-English chat (Latin script only)?
- [ ] Are typos/casing/emoji natural and not excessive?

## Summary counts

### Actions

| Value | Count |
| --- | ---: |
| create | 11 |
| do | 7 |
| edit | 10 |
| explain | 11 |
| find | 10 |
| fix | 12 |
| none | 10 |
| solve | 7 |
| suggest | 11 |
| summarize | 11 |

### Kinds

| Value | Count |
| --- | ---: |
| follow_up | 15 |
| greeting | 9 |
| topic | 68 |
| unclear | 8 |

### Languages

| Value | Count |
| --- | ---: |
| english | 70 |
| hinglish | 30 |

### Hinglish modes

| Value | Count |
| --- | ---: |
| english_matrix | 12 |
| hindi_matrix | 12 |
| roman_hindi | 6 |

### Noise profiles

| Value | Count |
| --- | ---: |
| clean | 25 |
| heavy | 10 |
| light | 45 |
| typo | 20 |

### Pair subtypes

| Value | Count |
| --- | ---: |
| change | 4 |
| detail | 4 |
| hidden | 7 |

### Categories (blind `category` label)

business_tax: 3, career: 3, coding: 3, concepts: 2, creative: 2, data_sheets: 2, document_generation: 2, email_messages: 5, entertainment: 2, farming: 2, file_analysis: 6, food: 2, general: 10, health: 2, ideas: 4, language: 3, latest_info: 2, legal: 3, math_reasoning: 7, my_account: 1, personal_finance: 4, personal_support: 3, planning: 5, shopping: 3, society: 2, study: 2, tech_help: 3, travel: 4, urgent: 4, writing: 4

### Rejected reasons

label_missing: 1, no_consensus: 5, too_little_hinglish: 9

## Rows

| # | ID | Kind | Action | Category | Chat cat. | Topic | Lang / mode | Noise / ops | Target / flags | Message | Previous |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | syn001 | follow_up | create | creative | creative | cousin turning 40 | english | light | match | now write one for a cousin turning 40 | write a funny birthday rhyme for my colleague |
| 2 | syn002 | topic | fix | urgent | urgent | subscription is still charging me after I cancelled it | english | clean | re-bucketed from topic/my_account/fix (chat_category=urgent expected=my_account, category=urgent expected=my_account) | my monthly subscription is still charging me after I cancelled it, what do I do | — |
| 3 | syn003 | unclear | summarize | entertainment | entertainment | — | hinglish / roman_hindi | typo / lowercase, typo:replace | re-bucketed from topic/entertainment/summarize (kind=unclear expected=topic, topic_empty) | tv series episode la short summary batao, kya hua tha | — |
| 4 | syn004 | topic | summarize | file_analysis | file_analysis | Uploaded contract me yeh clause | hinglish / english_matrix | clean | re-bucketed from topic/file_analysis/explain (action=summarize expected=explain); votes differ on topic | Uploaded contract me yeh clause ka matlab kya hai, simple words me samjhao | — |
| 5 | syn005 | topic | do | travel | travel | train rom Mumbai to Udaipur for Friday | english | typo / typo:delete | match | book train rom Mumbai to Udaipur for Friday | — |
| 6 | syn006 | follow_up | do | travel | travel | hotel | english | light / prefix:wait | match | wait only two people, and book the hotel too | book a three-day Jaipur trip for me |
| 7 | syn007 | topic | solve | math_reasoning | math_reasoning | probability of drawing a red card | english | typo / drop_apostrophe, typo:transpose, prefix:wait | match; votes differ on topic | wait whtas the probability of drawing a red card from a standard deck | — |
| 8 | syn008 | follow_up | edit | writing | writing | — | english | heavy / typo:replace, typo:insert | re-bucketed from follow_up/food/edit (chat_category=writing expected=food); votes differ on category,chat_category | shorten itg to vive lines | give me a simple cold coffee recipe |
| 9 | syn009 | topic | suggest | personal_support | personal_support | I miss my family back home | english | clean | match | I miss my family back home, what can I do to feel better | — |
| 10 | syn010 | topic | summarize | society | society | government policy article | hinglish / english_matrix | clean | match | can you summarize yeh government policy article ke main points, thoda short me batao | — |
| 11 | syn011 | topic | find | latest_info | latest_info | latest stock market movement today | english | clean | match | what's the latest stock market movement today | — |
| 12 | syn012 | topic | create | business_tax | business_tax | gst invoice format for small shop india | english | light / lowercase | re-bucketed from topic/business_tax/find (action=create expected=find) | gst invoice format for small shop india | — |
| 13 | syn013 | topic | fix | tech_help | tech_help | phone screen lock pattern bhool gaya | hinglish / roman_hindi | clean | match | phone screen lock pattern bhool gaya, kya karun | — |
| 14 | syn014 | topic | fix | tech_help | tech_help | laptop bluetooth keeps dropping | english | light | re-bucketed from topic/tech_help/suggest (action=fix expected=suggest) | my laptop bluetooth keeps dropping, which troubleshooting steps would you recommend | — |
| 15 | syn015 | follow_up | edit | planning | planning | — | hinglish / roman_hindi | light / hinglish_variant:thoda->thora, prefix:please, emoji:😭 | match; votes differ on topic | please ise thora short karo aur sirf ek week ke liye rakho 😭 | ek moving house checklist bana do |
| 16 | syn016 | topic | summarize | society | society | article on the history of that famous protest | english | light | match | summarize the article on the history of that famous protest | — |
| 17 | syn017 | topic | find | farming | farming | tomato crop ka aaj ka price | hinglish / english_matrix | clean | match | what is tomato crop ka aaj ka price | — |
| 18 | syn018 | topic | suggest | shopping | shopping | phone under 20000 | english | light / prefix:wait | match; votes differ on topic | wait best phone under 20000 | — |
| 19 | syn019 | topic | edit | legal | legal | legal notice | hinglish / hindi_matrix | light | match | mera legal notice thoda simple language me rewrite karo | — |
| 20 | syn020 | topic | summarize | file_analysis | file_analysis | puja vidhi ka screenshot | hinglish / english_matrix | heavy / hinglish_variant:karo->kro, typo:replace, typo:replace | re-bucketed from topic/spirituality/summarize (chat_category=file_analysis expected=spirituality, category=file_analysis expected=spirituality) | maune ek puja vidhi ka screenshot bheja hai, usme kya likha tai thoda summarize kro | — |
| 21 | syn021 | topic | find | study | study | upsc prelims exam date this year | english | typo / lowercase, typo:replace, prefix:hey | match | hey when is thf upsc prelims exam date this year | — |
| 22 | syn022 | greeting | none | general | general | — | english | light | match | hey, how's it going | — |
| 23 | syn023 | topic | do | personal_finance | personal_finance | credit card due date | hinglish / roman_hindi | typo / typo:insert | re-bucketed from topic/my_account/do (chat_category=personal_finance expected=my_account, category=personal_finance expected=my_account) | mera credit card due date xcheck karke remind karo | — |
| 24 | syn024 | greeting | none | general | general | — | english | light / prefix:so | match | so bye | — |
| 25 | syn025 | topic | summarize | entertainment | entertainment | lyrics of yte old Bollywood rain song | english | heavy / typo:replace, typo:transpose | match; votes differ on kind,topic | summarize the lyrics of yte old Bollywood rain song | — |
| 26 | syn026 | topic | fix | tech_help | tech_help | wifi keeps disconnecting and won't connect to laptop | english | clean | match | my wifi keeps disconnecting and won't connect to laptop | — |
| 27 | syn027 | topic | explain | language | language | difference in meaning between affect and effect | english | light / drop_apostrophe | match | whats the difference in meaning between affect and effect | — |
| 28 | syn028 | topic | explain | health | health | Beginner workout plan me strength training | hinglish / english_matrix | typo / typo:insert | match; votes differ on topic | Beginner workout plan me strength training kaise kaam karta hai, simple jme samjhao | — |
| 29 | syn029 | unclear | explain | general | general | — | english | typo / typo:delete | re-bucketed from unclear/concepts/explain (chat_category=general expected=concepts, category=general expected=concepts) | can you explain how something works in simple wods | — |
| 30 | syn030 | topic | find | personal_finance | personal_finance | loan ya budget ka status | hinglish / hindi_matrix | clean | re-bucketed from unclear/personal_finance/find (kind=topic expected=unclear, unclear_topic_nonempty) | mera loan ya budget ka status kya hai batao | — |
| 31 | syn031 | greeting | none | general | general | — | english | clean | match | bye | — |
| 32 | syn032 | topic | explain | business_tax | business_tax | GST registration | english | clean | match; votes differ on topic | how does GST registration work for a small home food business | — |
| 33 | syn033 | topic | explain | concepts | concepts | sky change colour at sunset | english | light | match | why does the sky change colour at sunset | — |
| 34 | syn034 | topic | suggest | language | language | affect or effect | english | heavy / abbrev:you->u, typo:replace, typo:replace, drop_terminal_punctuation, emoji:😊 | match | Could u suggest whixu word is better here, affect or effect, in a polite sentence 😊 | — |
| 35 | syn035 | unclear | summarize | concepts | concepts | — | hinglish / hindi_matrix | clean | match | science article ka summary batao | — |
| 36 | syn036 | topic | do | shopping | shopping | kitchen mixer under 3000 from a trusted store | english | light | match | order a kitchen mixer under 3000 from a trusted store | — |
| 37 | syn037 | unclear | create | document_generation | document_generation | — | hinglish / english_matrix | typo / typo:transpose | match | ek wodr file bana do | — |
| 38 | syn038 | topic | create | document_generation | document_generation | invoice template PDF | english | light / prefix:hey | match | hey make an invoice template PDF | — |
| 39 | syn039 | topic | suggest | ideas | ideas | 10 video ideas | hinglish / english_matrix | typo / typo:delete | re-bucketed from topic/ideas/create (action=suggest expected=create) | cooking channel ke liye 10 video ideas bana do, thoa unique | — |
| 40 | syn040 | topic | find | travel | travel | weekend train schedule from Ludhiana to Delhi | english | typo / typo:replace | re-bucketed from topic/latest_info/find (chat_category=travel expected=latest_info, category=travel expected=latest_info) | what is thw weekend train schedule from Ludhiana to Delhi | — |
| 41 | syn041 | follow_up | fix | my_account | my_account | — | english | light | match | still showing error and the button is not working | my payslip download is not working |
| 42 | syn042 | greeting | none | general | general | — | english | typo / abbrev:you->u, typo:insert | match | thank u for mhelp | — |
| 43 | syn043 | topic | fix | planning | planning | electricity bill reminder is not working | english | clean | match | my electricity bill reminder is not working and I keep missing payments | — |
| 44 | syn044 | topic | find | business_tax | business_tax | GST rate applies to homemade pickles and spice mixes | english | light / emoji:🔥 | match | what GST rate applies to homemade pickles and spice mixes 🔥 | — |
| 45 | syn045 | topic | suggest | ideas | ideas | thumbnail ideas for cookijng vidoe | english | heavy / typo:insert, typo:transpose | re-bucketed from topic/image_generation/suggest (chat_category=ideas expected=image_generation, category=ideas expected=image_generation) | thumbnail ideas for cookijng vidoe | — |
| 46 | syn046 | topic | fix | planning | planning | My to-do list is not working | english | clean | re-bucketed from unclear/planning/fix (kind=topic expected=unclear, unclear_topic_nonempty); votes differ on topic | My to-do list is not working and needs a fix | — |
| 47 | syn047 | topic | do | planning | planning | ice my knee after my evening run | english | light | re-bucketed from topic/health/do (chat_category=planning expected=health, category=planning expected=health) | remind me to ice my knee after my evening run | — |
| 48 | syn048 | topic | fix | urgent | urgent | bank account hacked money missing | english | light | match | bank account hacked money missing | — |
| 49 | syn049 | greeting | none | general | general | — | english | light / abbrev:thanks->thx, emoji:🙂 | match | thx, that was quick 🙂 | — |
| 50 | syn050 | unclear | edit | writing | writing | — | english | typo / typo:replace, emoji:😊 | re-bucketed from unclear/creative/edit (chat_category=writing expected=creative, category=writing expected=creative) | shotten the story and rewrite in a friendlier tone 😊 | — |
| 51 | syn051 | follow_up | edit | writing | writing | — | hinglish / english_matrix | light / hinglish_variant:karo->kro, prefix:bhai, emoji:🤔 | match | bhai thoda short bhi kro aur isi paragraph ka wording simple edit karo 🤔 | please rewrite yeh paragraph formal tone me, school notice ke liye |
| 52 | syn052 | topic | do | shopping | shopping | best wireless earbuds under 1500 | hinglish / roman_hindi | light / prefix:please, emoji:😊 | match | please best wireless earbuds under 1500 wale order kar do bhai 😊 | — |
| 53 | syn053 | topic | fix | coding | coding | Java program prints the wrong total | english | light | match | My Java program prints the wrong total even though the loop looks fine | — |
| 54 | syn054 | follow_up | create | email_messages | email_messages | sick day | english | light | re-bucketed from follow_up/writing/create (chat_category=email_messages expected=writing) | Now write a fresh one for a sick day. | Can you fix the grammar in my leave note? It sounds awkward. |
| 55 | syn055 | topic | find | study | study | class 10 physics exwm ka date | hinglish / english_matrix | typo / hinglish_variant:batao->bata do, typo:replace | match | class 10 physics exwm ka date kya hai bata do | — |
| 56 | syn056 | unclear | explain | legal | legal | — | english | light / lowercase | match | can you explain what the legal term means in simple words | — |
| 57 | syn057 | topic | fix | urgent | urgent | debit card is stolen | english | typo / typo:insert | re-bucketed from topic/urgent/do (action=fix expected=do) | My debit card is stolen, please block rthe card right now | — |
| 58 | syn058 | topic | find | personal_finance | personal_finance | today's fixed deposit interest rate for one year | english | light / abbrev:please->pls, prefix:wait | match | wait pls tell me today's fixed deposit interest rate for one year | — |
| 59 | syn059 | topic | create | travel | travel | 5-day Thailand itinerary | english | clean | match | Make a 5-day Thailand itinerary for me | — |
| 60 | syn060 | topic | solve | math_reasoning | math_reasoning | total distamnce | english | typo / typo:insert, prefix:please | match | please Speed 60 km/h for 2 hours, total distamnce? | — |
| 61 | syn061 | topic | edit | writing | writing | biology mock test notes | english | clean | re-bucketed from topic/study/edit (chat_category=writing expected=study, category=writing expected=study) | Rewrite my biology mock test notes in simple words please | — |
| 62 | syn062 | follow_up | suggest | personal_support | personal_support | — | hinglish / hindi_matrix | light | match | kya karna chahiye thoda batao | naya city me aake bahut lonely lag raha hai |
| 63 | syn063 | greeting | none | general | general | — | english | heavy / lowercase, typo:replace, typo:replace | match | hello tuege | — |
| 64 | syn064 | unclear | fix | coding | coding | — | hinglish / english_matrix | clean | match | Something is failing with an error, kya karu batao | — |
| 65 | syn065 | topic | solve | math_reasoning | math_reasoning | 25 kilometres to miles | english | clean | match | convert 25 kilometres to miles | — |
| 66 | syn066 | topic | summarize | file_analysis | file_analysis | uploaded cricket tournament format | english | clean | re-bucketed from topic/sports/summarize (chat_category=file_analysis expected=sports, category=file_analysis expected=sports) | summarise the uploaded cricket tournament format | — |
| 67 | syn067 | topic | find | latest_info | latest_info | live cricket score today | english | light / prefix:so, emoji:🙂 | match | so live cricket score today 🙂 | — |
| 68 | syn068 | topic | suggest | language | language | accha rtanslation tip | hinglish / hindi_matrix | typo / typo:transpose | re-bucketed from unclear/language/suggest (kind=topic expected=unclear, unclear_topic_nonempty); votes differ on topic | koi accha rtanslation tip batao | — |
| 69 | syn069 | topic | create | email_messages | email_messages | principal ko school bus timings puchne ke liye email | hinglish / hindi_matrix | clean | match | principal ko school bus timings puchne ke liye email likh do | — |
| 70 | syn070 | topic | summarize | file_analysis | file_analysis | payment schedule in thw uploaded client file | english | heavy / lowercase, typo:replace, typo:replace, prefix:wait | re-bucketed from topic/file_analysis/explain (action=summarize expected=explain); votes differ on topic | wait can you explain how ghe payment schedule in thw uploaded client file works? | — |
| 71 | syn071 | topic | explain | career | career | notice period | english | typo / drop_apostrophe, typo:replace | match | What does notice period mean in a job interview contezt? | — |
| 72 | syn072 | topic | create | coding | coding | python code for api timeout retry | english | light / lowercase, emoji:❤️ | match | write python code for api timeout retry ❤️ | — |
| 73 | syn073 | follow_up | edit | email_messages | email_messages | — | english | light / lowercase, drop_terminal_punctuation, prefix:hey | match | hey please shorten the email and keep the tone formal | Write a short follow-up email after my interview to the manager. |
| 74 | syn074 | topic | explain | health | health | 5k run training plan | hinglish / hindi_matrix | clean | re-bucketed from topic/sports/explain (chat_category=health expected=sports, category=health expected=sports); votes differ on category,chat_category | 5k run training plan kaise kaam karta hai batao | — |
| 75 | syn075 | follow_up | edit | food | food | — | hinglish / hindi_matrix | typo / typo:replace, emoji:🙂 | match | Kripya pichhle jawab mo thoda short karke edit kar dijiye 🙂 | Mujhe ek spicy chutney recipe batao |
| 76 | syn076 | topic | suggest | ideas | ideas | yoga class ploster | hinglish / hindi_matrix | heavy / hinglish_variant:batao->bata do, lowercase, typo:replace, typo:insert, emoji:😊 | re-bucketed from topic/image_generation/suggest (chat_category=ideas expected=image_generation, category=ideas expected=image_generation); votes differ on topic | kripya yoga class ploster le liye kuch accha design idea bata do 😊 | — |
| 77 | syn077 | topic | none | personal_support | personal_support | tired and unmotivated at work | english | typo / typo:insert, drop_terminal_punctuation | match | I feel very tired and unmotivated at work torday | — |
| 78 | syn078 | follow_up | edit | data_sheets | data_sheets | blank rows | english | light / abbrev:please->pls, drop_terminal_punctuation | match | pls edit the result to also remove blank rows | How do I remove duplicate rows in my Excel sheet? |
| 79 | syn079 | topic | find | career | career | current salary range for a data analyst in bengaluru | english | heavy / lowercase, typo:replace, typo:replace, drop_terminal_punctuation | match | what os thf current salary range for a data analyst in bengaluru | — |
| 80 | syn080 | topic | solve | math_reasoning | math_reasoning | equation 3x + 5 = 20 for x | english | typo / typo:replace, drop_terminal_punctuation | match; votes differ on topic | Could you please solve tte equation 3x + 5 = 20 for x | — |
| 81 | syn081 | follow_up | suggest | farming | farming | small quantities | english | light | match | what is the cheapest option for small quantities | how should i store onions after harvest |
| 82 | syn082 | topic | explain | career | career | notice period | hinglish / hindi_matrix | light / hinglish_variant:batao->btao | re-bucketed from topic/career/find (action=explain expected=find) | notice period ka matlab kya hota hai LinkedIn profile me btao | — |
| 83 | syn083 | topic | solve | math_reasoning | math_reasoning | paanch subject ke marks | hinglish / roman_hindi | clean | match | mere paanch subject ke marks 70 80 65 90 75 hain average nikaalo | — |
| 84 | syn084 | topic | create | email_messages | email_messages | apology email to the customer | english | light / abbrev:you->u | match | I'm planning my sister's wedding and messed up a vendor date, can u write an apology email to the customer? | — |
| 85 | syn085 | topic | fix | urgent | urgent | card is blocked after fraud | hinglish / english_matrix | light / lowercase | match | my card is blocked after fraud, kya karu batao urgently | — |
| 86 | syn086 | follow_up | create | creative | creative | — | hinglish / hindi_matrix | light / lowercase | match | ek aur naya caption bana do, thoda simple aur chhota | Meri chai shop ke liye ek tagline bana do, simple aur catchy ho. |
| 87 | syn087 | topic | solve | math_reasoning | math_reasoning | 25% off the price of 1800 | english | light / emoji:😊 | match | What's 25% off the price of 1800? 😊 | — |
| 88 | syn088 | follow_up | explain | personal_finance | personal_finance | risk part | english | light | match | how does the risk part work for a beginner | what is a mutual fund |
| 89 | syn089 | topic | do | planning | planning | sleep reminder for 10 pm after my night shift | english | light | re-bucketed from topic/health/do (chat_category=planning expected=health, category=planning expected=health) | Set a sleep reminder for 10 pm after my night shift | — |
| 90 | syn090 | topic | suggest | food | food | quick dinner ideas | english | light | match | I have leftover rice and dal, any quick dinner ideas? | — |
| 91 | syn091 | topic | summarize | file_analysis | file_analysis | uploaded excel sheet with joined columns | english | light | re-bucketed from topic/data_sheets/summarize (chat_category=file_analysis expected=data_sheets, category=file_analysis expected=data_sheets) | summarise the uploaded excel sheet with joined columns | — |
| 92 | syn092 | topic | solve | math_reasoning | math_reasoning | each person's share | english | clean | match | calculate each person's share for a 2400 rupee bill split among 6 friends | — |
| 93 | syn093 | greeting | none | general | general | — | english | light / drop_apostrophe, drop_terminal_punctuation | re-bucketed from topic/personal_support/none (chat_category=general expected=personal_support, kind=greeting expected=topic, category=general expected=personal_support, topic_empty) | Im really grateful for the small help today | — |
| 94 | syn094 | topic | create | email_messages | email_messages | friendly message to teacher about homework | english | clean | re-bucketed from topic/writing/create (chat_category=email_messages expected=writing, category=email_messages expected=writing) | write friendly message to teacher about homework | — |
| 95 | syn095 | topic | edit | data_sheets | data_sheets | sales total wale excel formula | hinglish / hindi_matrix | light / lowercase | match | sales total wale excel formula ko thoda simple edit karo | — |
| 96 | syn096 | unclear | suggest | ideas | ideas | — | english | light / lowercase, drop_terminal_punctuation, prefix:so | re-bucketed from unclear/ideas/create (action=suggest expected=create) | so can you brainstorm a few fresh options for me | — |
| 97 | syn097 | greeting | none | general | general | — | hinglish / english_matrix | heavy / hinglish_variant:thoda->thora, typo:replace, typo:insert | match | Hi, kaise ho? aamj thora tifed hoon. | — |
| 98 | syn098 | topic | summarize | file_analysis | file_analysis | uploaded temple visit plan for this weekend | english | clean | re-bucketed from topic/spirituality/summarize (chat_category=file_analysis expected=spirituality, category=file_analysis expected=spirituality) | summarise the uploaded temple visit plan for this weekend | — |
| 99 | syn099 | greeting | none | general | general | — | english | light / lowercase | match | hello, how are you today? | — |
| 100 | syn100 | follow_up | explain | legal | legal | — | english | light / drop_terminal_punctuation, prefix:hey | match | hey Please explain that again in simpler words, without the legal jargon | Could you please explain what a boundary agreement means in simple terms for my shop? |

## Pilot limitations

- Pilot: 100 rows cover all 33 categories and all 10 actions globally, not every category x action cell.
- One teacher model was served in this environment; blind action consensus uses two passes of that model; target mismatches are re-bucketed and flagged per strategy §7.
- A human review of the 100 rows is the human gate before scaling or training integration.
- Data.py/pair.py training integration is not part of this pilot.
