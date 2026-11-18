# 7. Style origins

*Status: planned. It needs the full-mix analysis (running) and uses the model for its second half.*

## The question

For each metal style: where does the sound first appear in the data set, who carried it forward, and does that agree
with the style's written history?

## Method

1. **A style as a measurable thing.** The style embedding gives every track an activation for each of 400 Discogs
   styles: Doom Metal, Speed Metal, Thrash, Power Metal, Black Metal, Stoner Rock, Progressive Metal, and so on. A
   band's activation in a given year is the average over what it had released by then.
2. **First appearance.** Tracks are ordered by year. For each style, the earliest bands whose activation is clearly
   above the level of their own time are its audible originators. "Above the level of their own time" matters: a
   1971 record is never as heavy as a 1991 one, so each track is compared with its contemporaries.
3. **Carriers.** For each later band strong in the style, the model's top influences are followed back in time,
   giving chains such as Black Sabbath, then Pentagram and Witchfinder General, then Candlemass, then the 1990s bands.
4. **Against the written history.** The origins that Wikipedia's genre articles state (stylistic origins, period,
   pioneers) are set beside the audio result, style by style, with agreements and disagreements listed.

## What the written histories say

Collected from fifty genre articles; a few of the best known:

| Style | Stated origins | Period and place | Bands of the data set named as pioneers |
|---|---|---|---|
| Heavy metal | blues rock, acid rock, psychedelic rock, hard rock | late 1960s, United Kingdom and United States | Black Sabbath, Deep Purple, Led Zeppelin |
| Doom metal | heavy metal, blues | early to mid 1970s | Black Sabbath, Trouble, Saint Vitus, Witchfinder General |
| New Wave of British Heavy Metal | heavy metal, hard rock, pub rock, progressive rock | late 1970s, United Kingdom | Diamond Head, Venom, Samson, Witchfynde, Pagan Altar |
| Speed metal | NWOBHM, heavy metal, punk rock | late 1970s and early 1980s | Judas Priest, Motörhead, Iron Maiden, Venom, Saxon |
| Thrash metal | NWOBHM, speed metal, hardcore punk | early 1980s | Metallica, Slayer, Anthrax, Megadeth, Venom, Exciter, Anvil |
| Black metal | thrash metal, death metal, hardcore punk | early to mid 1980s | Venom, Bathory, Celtic Frost, Hellhammer |
| Power metal | heavy metal, NWOBHM, speed metal, neoclassical metal | 1980s, Europe and United States | Judas Priest, Black Sabbath of the Dio years, Manilla Road, Jag Panzer, Cirith Ungol |
| Stoner rock | acid rock, doom metal, psychedelic rock | early 1990s, California | Kyuss, Black Sabbath, Sir Lord Baltimore |
| Sludge metal | hardcore punk, doom metal | mid 1980s | Black Flag, Black Sabbath |
| Progressive metal | heavy metal, progressive rock | mid 1980s | Queensrÿche, Fates Warning, King Crimson |

## The starting example

Traditional doom is the test case because its history is unusually clear: one band, one period. If the audio alone
cannot point from the doom bands of the 1980s back to Black Sabbath's first six albums, the method does not work.
If it can, the interesting part begins: the styles whose origins are argued about.
