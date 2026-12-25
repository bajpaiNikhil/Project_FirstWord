# v2 on the phone: 100-query check (2026-12-24)

**Score: 65/100** with topic cutoff 0.10. It was 62/100 with the old cutoff of 0.30. A pass needs the right category, kind and topic. The opening line is a fixed template, so it is not scored.

| part | right |
|---|---|
| category | 89/100 |
| kind | 96/100 |
| topic | 72/100 (21 partial, 7 wrong or missing) |

With partial topics allowed: 84/100. The cutoff was chosen on dev data (topic right 79.0% -> 81.7%, missing 7.5% -> 3.2%), not on these 100.

Phone CPH2413, ONNX, 2 threads. Queries written by Claude, none in training. Labels by claude-opus-5-6 without seeing v2's answers; topics judged by claude-opus-5-6. After the cutoff change only the 5 changed topics were judged again.

## Training labels, checked on 200 random rows
claude-opus-5-6 labelled 200 training rows blind. It agreed with the training label on category, kind and topic for 133 of 200.
Category differed on 24, kind on 13, topic on 35 of the 179 rows both call `topic` (training topic shorter in 3, longer in 13).
Some differences are close calls or Opus mistakes, so do not swap labels blindly. All 527 `my_account` rows have no topic label.
The `urgent` templates in `data.py` label only the thing ("my {t} got hacked" -> "bank account").

## Failures

| id | message | category | kind | topic v2 picked | topic Opus picked | topic verdict |
|---|---|---|---|---|---|---|
| q001 | should i prepay my home loan or invest in mutual funds | personal_finance | topic | home loan | prepay my home loan or invest in mutual funds | partial: Loses the prepay versus mutual funds comparison |
| q008 | i lost my wallet with all my cards in it | urgent | topic | wallet with all my cards | lost my wallet | partial: Omits that the wallet was lost |
| q012 | why does my recyclerview flicker when i call notifyDataSetChanged | **tech_help**, should be coding | topic | recyclerview | recyclerview flicker | partial: Loses the flicker and notifyDataSetChanged issue |
| q013 | make a table comparing these three plans | data_sheets | **topic**, should be vague | table comparing these three plans | (none) | wrong |
| q015 | plan my sunday so i can study and also hit the gym | planning | topic | sunday | my sunday | partial: Only the day; loses planning, study and gym |
| q017 | make a packing checklist for a trek | **travel**, should be planning | topic | packing checklist for a trek | packing checklist for a trek | right |
| q018 | tell me about yourself, how to answer in an interview | career | topic | interview | tell me about yourself | partial: Loses the specific question, "tell me about yourself". |
| q020 | how is the president of india elected | society | topic | president of india | president of india elected | partial: Loses the election process, which is essential |
| q021 | neet ki taiyari kaise karu ghar se | **farming**, should be study | topic | neet ki taiyari | neet ki taiyari | right |
| q024 | last date to file itr for a small business | business_tax | topic | itr for a small business | last date to file itr for a small business | partial: Loses the filing deadline being asked about |
| q027 | make this sentence sound more professional: hey can u send the file asap | writing | **vague**, should be topic | (none) | send the file asap | wrong: Empty despite clear sentence rewriting subject |
| q031 | is it affect or effect in this sentence | language | **vague**, should be topic | (none) | affect or effect | wrong: Empty despite clear subject: affect or effect |
| q034 | mann nahi lag raha kisi kaam me | **health**, should be personal_support | topic | lag | mann nahi lag raha | wrong: Meaningless verb fragment; misses lack of motivation |
| q040 | 3 din me jaipur me kya kya dekh sakte hain | travel | topic | jaipur | jaipur | partial: Names the city but loses three-day sightseeing |
| q041 | ek choti si shayari likho dosti par | **spirituality**, should be creative | topic | likho dosti | shayari likho dosti par | partial: Has friendship but drops shayari; includes the verb "likho". |
| q042 | how much water does sugarcane need | farming | topic | sugarcane | water does sugarcane need | partial: Loses water requirement, the essential question |
| q043 | how to save 20k a month on a 60k salary | personal_finance | topic | 20k a month on a 60k salary | save 20k a month on a 60k salary | partial: Cuts off saving, leaving only unclear amounts |
| q048 | if a train covers 240 km in 3 hours how far does it go in 5 hours | math_reasoning | topic | 240 km in 3 hours | train covers 240 km in 3 hours | partial: Only given figures; loses train and distance question |
| q053 | nobody at work talks to me | **urgent**, should be personal_support | topic | work talks | nobody at work talks to me | wrong: Fragment misrepresents being ignored by coworkers |
| q057 | do freelancers have to register for gst | business_tax | topic | gst | freelancers have to register for gst | partial: Loses freelancers and registration |
| q061 | should i switch from testing to android development | **tech_help**, should be career | topic | testing to android development | switch from testing to android development | right |
| q063 | what happens to my cibil if i miss one emi | personal_finance | topic | cibil | cibil if i miss one emi | partial: Loses the missed emi |
| q064 | can my employer hold my last month salary if i resign | legal | topic | last month salary | employer hold my last month salary | partial: Loses employer withholding and resignation |
| q065 | create a pdf certificate for a quiz winner | document_generation | topic | quiz winner | pdf certificate for a quiz winner | partial: Misses the certificate, the main thing requested |
| q069 | compare the two spreadsheets i uploaded | file_analysis | topic | (none) | two spreadsheets | wrong: Empty although the spreadsheets are a clear subject |
| q072 | my account is locked and i cant login please help | urgent | topic | account | account is locked | partial: Loses the locked and login problem |
| q073 | are you a real person | general | **greeting**, should be topic | (none) | real person | wrong: Empty although asking about being a real person |
| q074 | make a ppt on water conservation | **business_tax**, should be document_generation | topic | ppt on water conservation | water conservation | right |
| q076 | what are the key points in the attached contract | **legal**, should be file_analysis | topic | attached contract | attached contract | right |
| q078 | aaj kal gehu ka msp kitna hai | farming | topic | msp | gehu ka msp | partial: Loses gehu, the crop being asked about |
| q080 | my laptop fan is making a loud noise | tech_help | topic | laptop fan | laptop fan is making a loud noise | partial: Loses the loud noise problem |
| q092 | make flashcards for the periodic table | **document_generation**, should be study | topic | flashcards for the periodic table | flashcards for the periodic table | right |
| q095 | fix the grammar: me and him was going to the market yesterday | writing | topic | me and him was going to the market yesterday | me and him was going to the market yesterday | partial: Gives the sentence but loses the grammar fix |
| q098 | is the ipad worth buying for note taking | **tech_help**, should be shopping | topic | ipad worth buying for note taking | ipad worth buying for note taking | right |
| q100 | someone is using my photo without permission, can i sue | legal | topic | photo | using my photo without permission | partial: Loses unauthorized use and suing |
