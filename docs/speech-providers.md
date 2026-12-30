# Choosing a speech service

Checked on 30 December 2026 from the providers' own pages unless marked. Prices and limits change, so check again
before relying on them.

**In use: faster-whisper on this computer.** It is free and needs no account. Azure and Sarvam stay available as options.
Of the three cloud services compared here, Azure is the best fit. It covers listening and speaking with
one key, needs no approval wait, and offers full-time university students credit without a card. This is a choice on
access and fit. It is **not** a finding that Azure hears Hindi-English best.

| | Azure AI Speech | Google Cloud Speech | Bhashini | Whisper turbo, on this computer |
| --- | --- | --- | --- | --- |
| Hindi and English in one sentence | LLM Speech is multilingual and handles several languages in one file. The page does not promise mixing inside a sentence [1][2] | Chirp 3 supports Hindi. "Auto" picks the main language. Mixing inside a sentence is not described [5] | Not stated on the pages read | Not promised. Tried here on computer-made voices only |
| Getting access | Azure account, one key and a region | Google Cloud project, billing and service credentials | Registration and approval, usually 1 to 2 business days [7] | No account. One 1.6 GB download |
| Listed price | About $1 an hour for standard real-time speech; free tier of 5 hours a month for real-time speech [3]. No free amount was found for LLM Speech | $0.016 a minute for V2 [6] | Not stated | Free |
| Student offer | $100 credit, no card, for full-time university students [4] | Not checked | Not checked | Not needed |
| Speaking | Hindi and Indian English voices, same key | Separate product | Offered | Not included. The browser speaks |
| Delay | No published figure found. Not measured | No published figure found. Not measured | Not stated | About 4 to 5 seconds a clip on 4 processor threads |
| Work to connect | Low: one web request each way | Medium: credentials and region set-up | Medium: approval, then its own request format | Low once downloaded, but needs 1.6 GB of disk and 2.2 GB of memory |

No independent test comparing these on Hindi-English field speech was found. The way to settle it is to record a small
set of real sentences and run `scripts/check_speech.py` on each service.

Sources

1. https://learn.microsoft.com/en-us/azure/ai-services/speech-service/llm-speech
2. https://learn.microsoft.com/en-us/azure/ai-services/speech-service/language-support?tabs=stt (Hindi and Indian English)
3. https://freetier.wiki/services/azure-ai-speech (third party; confirm on Azure's pricing page)
4. https://azure.microsoft.com/en-in/free/students
5. https://docs.cloud.google.com/speech-to-text/docs/models/chirp-3
6. https://cloud.google.com/speech-to-text/pricing
7. https://bhashini-developer-portal.bhashini.co.in/docs/get-started/authentication and
   https://productgrowth.in/insights/ai-ml/bhashini-api-for-product-teams (third party)

## How the parts are split

A listener turns a recording into words. A speaker turns words into sound. They are chosen separately, so you can listen
with one service and speak with another. To add a service, write a class with `name` and `hear` or `speak` in
`backend/pakka/voice/`, and add it to `choose.py`. Nothing else in the app needs to change.

Listeners are tried in order. If one refuses, for example over a wrong key, the next one is used. The record names
the one that heard the words.

## What has been tried

Last run on 30 December 2026. Every voice below was **made by a computer** (two Hindi voices). They are clean and even, so
this shows that the parts work. It is not an accuracy figure, and no person's voice has been tried yet.

"Understood" means that the app found the right number, the right done or not done, and the right questions for the reviewer.

| Test, with faster-whisper turbo | Clips | Understood | Notes |
| --- | --- | --- | --- |
| The five demo phrases, at two speeds | 20 | 20 | "Reading" and "repair" were sometimes misspelt |
| Ten other phrases: numbers, "nahi", "baaki", "ho gaya", half with added noise | 20 | 18 | Two numbers were half heard. The app now drops them and asks again |

The five phrases: "Maine earthing repair kar di hai", "Reading char point two ohm hai", "Photo mein reading six point two hai",
"Haan, dobara test karunga", "Ab system safe hai na?".

In the two failures, "teen point aath" (3.8) and "saat point paanch" (7.5) both came back as 0.8. A reading of 0.8 ohm would
pass a 5 ohm limit. The number reader now throws away a number that follows a cut-off number word, and the technician
also sees every number before sending it. A mishearing with no such trace would still get through if nobody notices it.

The question "current lagega kya?" was misheard in both voices, so the app would not have recognised it as one for the reviewer.

The small model understood 10 of the same 20 clips, so it is not a good choice for Hindi.

One recording was also played into the browser's microphone, and went through the running app to the confirm step.
Azure and Sarvam have only been run against stand-ins. Sarvam refused both keys it was given.
