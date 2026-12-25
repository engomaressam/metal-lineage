# 10. References

## Earlier work on musical influence from audio

- B. G. Morton and Y. E. Kim, "Acoustic Features for Recognizing Musical Artist Influence", IEEE International
  Conference on Machine Learning and Applications (ICMLA), 2015. Influence pairs from the AllMusic guide; constant-Q
  features with support vector machines, and learned features with a deep belief network.
  https://researchdiscovery.drexel.edu/esploro/outputs/conferenceProceeding/Acoustic-Features-for-Recognizing-Musical-Artist/991019167473604721
- B. G. Morton, "A Data-Driven Approach to Recognizing Influence Between Musical Artists", doctoral thesis, Drexel
  University, 2016. https://researchdiscovery.drexel.edu/esploro/outputs/doctoral/991014632841204721
- U. Shalit, D. Weinshall and G. Chechik, "Modeling Musical Influence with Topic Models", International Conference
  on Machine Learning (ICML), 2013. A dynamic topic model over audio features; its influence measure is compared with
  the AllMusic influence graph. https://www.cs.huji.ac.il/~daphna/papers/ShalitEtAl_ICML2013.pdf

## Earlier work on heaviness

Read for [document 11](11-further-analyses.md), "The science of heaviness". Each of them asked people; this project
did not.

- H. M. Berger and C. Fales, "'Heaviness' in the Perception of Heavy Metal Guitar Timbres: The Match of Perceptual and
  Acoustic Features over Time", in P. D. Greene and T. Porcello (eds.), "Wired for Sound: Engineering and Technologies
  in Sonic Cultures", 2005, pages 181 to 197. As later authors summarise it, it ties heaviness to the distortion of
  the guitar: energy in the highs, loudness and dissonance.
- I. Czedik-Eysenberg, D. Knauf and C. Reuter, "'Hardness' as a semantic audio descriptor for music using automatic
  feature extraction", INFORMATIK 2017, Lecture Notes in Informatics, pages 101 to 110,
  https://doi.org/10.18420/in2017_06 . By its abstract: 40 listeners rated 62 excerpts, and a regression on measured
  features agreed with their ratings at r = 0.86.
- J.-P. Herbst and M. Mynett, "What is 'Heavy' in Metal? A Netnographic Analysis of Online Forums for Metal Musicians
  and Producers", Popular Music and Society 45 (5), 2022, pages 633 to 653,
  https://doi.org/10.1080/03007766.2022.2114155 . How musicians and producers use the word.

## Models and tools

- P. Alonso-Jiménez, X. Serra and D. Bogdanov, "Music Representation Learning Based on Editorial Metadata from
  Discogs", International Society for Music Information Retrieval Conference (ISMIR), 2022. The Discogs-EffNet
  embeddings used here. https://zenodo.org/record/7316790
- Essentia models (Music Technology Group, Universitat Pompeu Fabra): https://essentia.upf.edu/models.html .
  Licensed CC BY-NC-SA 4.0.
- S. Rouard, F. Massa and A. Défossez, "Hybrid Transformers for Music Source Separation", ICASSP 2023. The `htdemucs`
  model. https://github.com/adefossez/demucs
- B. McFee and others, librosa: audio and music analysis in Python. https://librosa.org
- G. Ke and others, "LightGBM: A Highly Efficient Gradient Boosting Decision Tree", NeurIPS 2017.

## Data sources

- MusicBrainz: https://musicbrainz.org . Core data (artists, release groups, links) is CC0; tags and genres are
  CC BY-NC-SA 3.0.
- Wikidata: https://www.wikidata.org . CC0.
- Wikipedia, English edition: band and genre articles. Text is CC BY-SA 4.0; every documented influence keeps the URL
  of the article it came from.
- Cover Art Archive: https://coverartarchive.org , for album covers by MusicBrainz release group.
- ListenBrainz: https://listenbrainz.org . Similar artists, and how many people have played an album (read on 23 and 24
  December 2026). CC0.
- Discogs data dumps: https://www.discogs.com/data/ . Line-ups, name variants, and the styles that its users give a
  release. CC0.

## Lists of the greatest metal albums

Compared with the essential collection in [document 11](11-further-analyses.md).

- Rolling Stone, "The 100 Greatest Metal Albums of All Time", 2017.
  https://www.rollingstone.com/music/music-lists/the-100-greatest-metal-albums-of-all-time-113614/
- Consequence, "75 Best Metal Albums of All Time", 2025. https://consequence.net/list/best-metal-albums-of-all-time/
- SPIN, "The 40 Greatest Metal Albums of All Time", 2002. https://www.spin.com/2019/10/best-metal-albums/

## Songs named in the two halves of a song

What [document 11](11-further-analyses.md) says about the form of three songs follows the English Wikipedia, read on
24 December 2026: "Bohemian Rhapsody" (a ballad, a guitar solo, then the opera section from 3:03) and "Welcome Home
(Sanitarium)" (clean verses and a heavy finale, a pattern that the article says Metallica set with "Fade to Black").

## Albums named in the risk penalty

For the test with well-known albums in [document 11](11-further-analyses.md), twenty albums were written down beforehand
as "said to leave the band's sound" or "said to stay". Afterwards the English Wikipedia article of each album was read (24
December 2026). What it says about the sound:

| Album | Written down as | The article |
|---|---|---|
| Metallica, Load | leaves | "strayed away from their thrash metal roots in favor of a hard rock sound" |
| Metallica, St. Anger | leaves | "departed from Metallica's signature style" |
| Megadeth, Risk | leaves | "the great deviation from the band's traditional sound" |
| Judas Priest, Turbo | leaves | "the band's change to a commercial glam metal sound", with synthesisers for the first time |
| Black Sabbath, Seventh Star | leaves | "a drastic, and intentional, departure from the trademark Sabbath sound"; planned as a solo album of Tony Iommi |
| Queensrÿche, Hear in the Now Frontier | leaves | "Many listeners criticized the band's shift to a more mainstream sound" |
| Paradise Lost, Host | leaves | "moving further away from their previous metal sound", towards synth-pop (not in the data set) |
| Sepultura, Roots | leaves | Brazilian percussion, and riffs that draw on the nu metal of the time |
| Bathory, Hammerheart | leaves | continues the "transition away from black metal to what became recognized as Viking metal" |
| Ulver, Perdition City | leaves | "elements of trip hop, jazz, ambient music, spoken word and electronica" |
| Darkthrone, A Blaze in the Northern Sky | leaves | "Darkthrone's abrupt transition from death metal to black metal" (not in the data set) |
| Slayer, Diabolus in Musica | leaves | "described as Slayer's most experimental" |
| Helloween, Chameleon | leaves | "their most musically adventurous release" |
| Kreator, Endorama | leaves | "The gothic metal influences were the most prominent on this release" |
| Iron Maiden, The X Factor | leaves | "a darker tone than the band's first nine releases"; a new singer |
| Celtic Frost, Cold Lake | leaves | marketed as glam metal, but "the album has more of a traditional heavy metal sound" |
| Anathema, Judgement | leaves | the article says nothing about the sound; the band's article describes a turn to atmospheric sounds and clean vocals from 1996 on |
| Motörhead, 1916 | stays | a review quoted there: "the band's sound hadn't changed much"; two songs are called stylistic departures |
| AC/DC, Black Ice | stays | reviews praised "its resemblance to the classic AC/DC sound" |
| Running Wild, Victory | stays | the article says nothing about the sound |

For Judgement and Victory the label is my own reading of the band's history. For Cold Lake the article and the measure agree
with each other and not with the album's reputation.

## Sentences quoted in the science of heaviness

The page "What makes metal heavy?" quotes 107 sentences from the English Wikipedia, each with a link to the article it
comes from, in the copy of the articles that the project read in December 2026. Text of Wikipedia is licensed CC BY-SA
4.0. A quotation is at most 250 characters long and is cut at whole words, with a mark where it is cut. What each
sentence was taken to say (heavier, softer, the heaviest) is my reading, and the table of all 111 readings is in the
repository beside the code.

## Facts named with the blues shuffle

That heavy metal grew out of blues rock follows the English Wikipedia, "Heavy metal music", and so do the dates of two
first albums, in the articles "Kill 'Em All" (Metallica, 25 July 1983) and "Show No Mercy" (Slayer, 3 December 1983). All
three were looked up on 25 December 2026. How the beat of the 280 songs of the test goes is not taken from a source: the
list was written down from general knowledge of the songs, before any of them was measured, and has not been checked
against sheet music.
