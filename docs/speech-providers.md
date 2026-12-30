# Choosing a speech service

Checked on 30 December 2026 from the providers' own pages unless marked. Prices and limits change, so check again
before relying on them.

**Choice: Azure AI Speech, with Whisper on this computer as the fallback.** Azure covers listening and speaking with
one key, needs no approval wait, and offers full-time university students credit without a card. This is a choice on
access and fit. It is **not** a finding that Azure hears Hindi-English best.

| | Azure AI Speech | Google Cloud Speech | Bhashini | Whisper turbo, on this computer |
| --- | --- | --- | --- | --- |
| Hindi and English in one sentence | LLM Speech is multilingual and handles several languages in one file. The page does not promise mixing inside a sentence [1][2] | Chirp 3 supports Hindi. "Auto" picks the main language. Mixing inside a sentence is not described [5] | Not stated on the pages read | Not promised. Tried here on computer-made voices only |
| Getting access | Azure account, one key and a region | Google Cloud project, billing and service credentials | Registration and approval, usually 1 to 2 business days [7] | No account. One 540 MB download |
| Listed price | About $1 an hour for standard real-time speech; free tier of 5 hours a month for real-time speech [3]. No free amount was found for LLM Speech | $0.016 a minute for V2 [6] | Not stated | Free |
| Student offer | $100 credit, no card, for full-time university students [4] | Not checked | Not checked | Not needed |
| Speaking | Hindi and Indian English voices, same key | Separate product | Offered | Not included. The browser speaks |
| Delay | No published figure found. Not measured | No published figure found. Not measured | Not stated | 1.4 to 4.4 seconds a clip on a 2-thread test |
| Work to connect | Low: one web request each way | Medium: credentials and region set-up | Medium: approval, then its own request format | Low once downloaded, but needs about 1 GB of disk |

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

- **Azure and Sarvam:** the request and every failure path, against stand-ins. Neither has turned a real recording into
  words here. Sarvam refused both keys it was given.
- **Whisper turbo:** run for real through the app, on short phrases from two computer-made Hindi voices. It got simple
  readings and "nahi" right most of the time, and misheard "earthing" and one "chhah" (six). These voices are clean and
  even, so this is a check that it works, not an accuracy result.
- **A real person's voice:** not tried with any service.

One misheard clip turned "6.2 ohm" into "2 ohm". The number reader now drops a number when one side of "point" was not
understood, and the app asks again.
