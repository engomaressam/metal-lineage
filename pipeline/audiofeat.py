"""Interpretable audio descriptors, shared by the full-mix stage and the stem stage.

Every function takes mono float32 audio and returns a flat dict of named numbers, so the feature tables stay
readable: tempo, pulse, root-movement intervals of the riffs, register, brightness, kick-drum density, vocal
pitch and "pitchedness", lead-guitar activity, and so on.
"""
import numpy as np
import librosa
from scipy.signal import resample_poly

SR = 16000          # analysis rate for rhythm / pitch (cache is 32 kHz: exact 2:1 decimation)
HOP = 256           # 16 ms
KS_MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
KS_MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
EPS = 1e-10


def to16(y32):
    return resample_poly(y32, 1, 2).astype(np.float32)


def db(x):
    return float(10 * np.log10(x + EPS))


def safe(v):
    v = float(v)
    return v if np.isfinite(v) else 0.0


# ----------------------------------------------------------------------------------------------------------------
def spectral(y32, sr=32000, prefix=""):
    """Timbre, brightness and production descriptors from the full-band signal."""
    f = {}
    S = np.abs(librosa.stft(y32, n_fft=2048, hop_length=1024)) ** 2
    freqs = librosa.fft_frequencies(sr=sr, n_fft=2048)
    tot = S.sum() + EPS
    for name, lo, hi in [("sub", 20, 60), ("bass", 60, 250), ("lowmid", 250, 2000), ("highmid", 2000, 6000), ("high", 6000, 16000)]:
        f[f"{prefix}band_{name}"] = safe(S[(freqs >= lo) & (freqs < hi)].sum() / tot)
    mag = np.sqrt(S)
    f[f"{prefix}centroid"] = safe(librosa.feature.spectral_centroid(S=mag, sr=sr).mean())
    f[f"{prefix}centroid_sd"] = safe(librosa.feature.spectral_centroid(S=mag, sr=sr).std())
    f[f"{prefix}rolloff85"] = safe(librosa.feature.spectral_rolloff(S=mag, sr=sr, roll_percent=0.85).mean())
    f[f"{prefix}bandwidth"] = safe(librosa.feature.spectral_bandwidth(S=mag, sr=sr).mean())
    f[f"{prefix}flatness"] = safe(librosa.feature.spectral_flatness(S=mag).mean())
    con = librosa.feature.spectral_contrast(S=mag, sr=sr, n_bands=6).mean(axis=1)
    for i, c in enumerate(con):
        f[f"{prefix}contrast{i}"] = safe(c)
    flux = np.sqrt((np.diff(mag / (mag.sum(axis=0, keepdims=True) + EPS), axis=1) ** 2).sum(axis=0))
    f[f"{prefix}flux"] = safe(flux.mean())
    mel = librosa.feature.melspectrogram(S=S, sr=sr, n_mels=64, fmax=16000)
    mf = librosa.feature.mfcc(S=librosa.power_to_db(mel), n_mfcc=20)
    for i in range(20):
        f[f"{prefix}mfcc{i}"] = safe(mf[i].mean())
    for i in range(1, 13):
        f[f"{prefix}mfcc{i}_sd"] = safe(mf[i].std())
    rms = librosa.feature.rms(y=y32, frame_length=2048, hop_length=1024)[0]
    rdb = 20 * np.log10(rms + 1e-6)
    f[f"{prefix}rms_db"] = safe(rdb.mean())
    f[f"{prefix}loud_range"] = safe(np.percentile(rdb, 95) - np.percentile(rdb, 10))
    f[f"{prefix}crest"] = safe(np.max(np.abs(y32)) / (np.sqrt(np.mean(y32 ** 2)) + 1e-6))
    f[f"{prefix}zcr"] = safe(librosa.feature.zero_crossing_rate(y32, frame_length=2048, hop_length=1024).mean())
    return f


def rhythm(y16, prefix="", n_beat_bins=24):
    """Tempo, pulse clarity, onset density and a tempo-normalised beat spectrum."""
    f = {}
    oenv = librosa.onset.onset_strength(y=y16, sr=SR, hop_length=HOP, aggregate=np.median)
    fps = SR / HOP
    if oenv.max() <= 0:
        for k in ["tempo", "tempo2", "tempo_ratio", "pulse_clarity", "onset_rate", "beat_cv", "onset_sd"]:
            f[prefix + k] = 0.0
        for i in range(n_beat_bins):
            f[f"{prefix}beatspec{i:02d}"] = 0.0
        return f, oenv, np.array([], dtype=int), np.array([], dtype=int)
    ac = librosa.autocorrelate(oenv - oenv.mean(), max_size=int(fps * 4))
    ac = ac / (ac[0] + EPS)
    lags = np.arange(1, len(ac))
    bpm = 60.0 * fps / lags
    # beat spectrum on a log tempo axis, 30..480 BPM
    edges = np.geomspace(30, 480, n_beat_bins + 1)
    for i in range(n_beat_bins):
        m = (bpm >= edges[i]) & (bpm < edges[i + 1])
        f[f"{prefix}beatspec{i:02d}"] = safe(ac[1:][m].max()) if m.any() else 0.0
    prior = np.exp(-0.5 * (np.log2(bpm / 120.0) / 1.0) ** 2)
    cand = ac[1:] * prior
    ok = (bpm >= 40) & (bpm <= 300)
    if ok.any():
        i1 = np.argmax(np.where(ok, cand, -1))
        t1 = bpm[i1]
        mask2 = ok & ((bpm < t1 * 0.8) | (bpm > t1 * 1.25))
        i2 = np.argmax(np.where(mask2, cand, -1)) if mask2.any() else i1
        f[prefix + "tempo"] = safe(t1)
        f[prefix + "tempo2"] = safe(bpm[i2])
        f[prefix + "tempo_ratio"] = safe(ac[1:][i2] / (ac[1:][i1] + EPS))
        f[prefix + "pulse_clarity"] = safe(ac[1:][ok].max())
    else:
        f.update({prefix + "tempo": 0.0, prefix + "tempo2": 0.0, prefix + "tempo_ratio": 0.0, prefix + "pulse_clarity": 0.0})
    onsets = librosa.onset.onset_detect(onset_envelope=oenv, sr=SR, hop_length=HOP, backtrack=False)
    f[prefix + "onset_rate"] = safe(len(onsets) / (len(y16) / SR))
    f[prefix + "onset_sd"] = safe(oenv.std() / (oenv.mean() + EPS))
    try:
        _, beats = librosa.beat.beat_track(onset_envelope=oenv, sr=SR, hop_length=HOP, start_bpm=f[prefix + "tempo"] or 120)
        ibi = np.diff(beats) / fps
        f[prefix + "beat_cv"] = safe(ibi.std() / (ibi.mean() + EPS)) if len(ibi) > 3 else 0.0
    except Exception:
        beats = np.array([], dtype=int)
        f[prefix + "beat_cv"] = 0.0
    return f, oenv, onsets, beats


def cqt_low(y16):
    """Constant-Q magnitude, C1 (32.7 Hz) upward, 7 octaves, semitone bins. Rows are MIDI 24..107."""
    C = np.abs(librosa.cqt(y16, sr=SR, hop_length=512, fmin=librosa.note_to_hz("C1"), n_bins=84, bins_per_octave=12))
    return C


def harmony(C, onsets_256, prefix="", duration=30.0):
    """Key-invariant pitch-class profile, riff root movement, register."""
    f = {}
    P = C ** 2
    chroma = np.zeros((12, C.shape[1]))
    for b in range(C.shape[0]):
        chroma[b % 12] += P[b]
    mean_ch = chroma.mean(axis=1)
    mean_ch = mean_ch / (mean_ch.sum() + EPS)
    best = (-2, 0, 0)
    for k in range(12):
        prof = np.roll(mean_ch, -k)
        for mode, tmpl in ((0, KS_MAJOR), (1, KS_MINOR)):
            r = np.corrcoef(prof, tmpl)[0, 1]
            if r > best[0]:
                best = (r, k, mode)
    r_best, key, mode = best
    rot = np.roll(mean_ch, -key)
    for i in range(12):
        f[f"{prefix}deg{i:02d}"] = safe(rot[i])
    f[prefix + "key_clarity"] = safe(r_best)
    f[prefix + "minor"] = float(mode)
    f[prefix + "chroma_entropy"] = safe(-(mean_ch * np.log2(mean_ch + EPS)).sum())

    # riff roots: strongest pitch class in the low register (C1..B3), one per inter-onset segment
    low = P[:36]
    low_ch = np.zeros((12, C.shape[1]))
    for b in range(36):
        low_ch[b % 12] += low[b]
    on = np.unique(np.clip((np.asarray(onsets_256) * HOP / 512).astype(int), 0, C.shape[1] - 1))
    bounds = np.concatenate([[0], on, [C.shape[1]]])
    roots, durs = [], []
    thr = np.median(low_ch.sum(axis=0)) * 0.3
    for a, b in zip(bounds[:-1], bounds[1:]):
        if b - a < 2:
            continue
        seg = low_ch[:, a:b].mean(axis=1)
        if seg.sum() < thr:
            continue
        roots.append(int(np.argmax(seg)))
        durs.append(b - a)
    trans = np.zeros(12)
    rel = np.zeros(12)
    if roots:
        roots = np.array(roots)
        durs = np.array(durs, dtype=float)
        hist = np.bincount(roots, weights=durs, minlength=12)
        tonic = int(np.argmax(hist))
        rel = np.roll(hist, -tonic) / (hist.sum() + EPS)
        ch = roots[1:] != roots[:-1]
        iv = (roots[1:] - roots[:-1]) % 12
        if ch.any():
            trans = np.bincount(iv[ch], minlength=12).astype(float)
            trans /= trans.sum()
        f[prefix + "root_change_rate"] = safe(ch.sum() / duration)
        f[prefix + "root_entropy"] = safe(-(rel * np.log2(rel + EPS)).sum())
    else:
        f[prefix + "root_change_rate"] = 0.0
        f[prefix + "root_entropy"] = 0.0
    for i in range(12):
        f[f"{prefix}rootdeg{i:02d}"] = safe(rel[i])       # share of time on each root, relative to the main root
    for i in range(1, 12):
        f[f"{prefix}rootmove{i:02d}"] = safe(trans[i])    # root movement by i semitones (6 = tritone)
    # register: lowest strongly present semitone and the energy-weighted mean pitch of the low range
    spec = P[:48].mean(axis=1)
    spec_s = np.convolve(spec, [0.25, 0.5, 0.25], mode="same")
    strong = np.where(spec_s >= 0.2 * spec_s.max())[0]
    f[prefix + "low_note"] = safe(24 + (strong[0] if len(strong) else 0))
    f[prefix + "low_centroid"] = safe(24 + (np.arange(48) * spec).sum() / (spec.sum() + EPS))
    # harmonic rhythm: how fast the pitch-class content changes
    cn = chroma / (np.linalg.norm(chroma, axis=0, keepdims=True) + EPS)
    step = 8  # ~0.25 s
    if cn.shape[1] > 2 * step:
        a, b = cn[:, :-step], cn[:, step:]
        f[prefix + "harm_change"] = safe(1 - (a * b).sum(axis=0).mean())
    else:
        f[prefix + "harm_change"] = 0.0
    return f


def mix_features(y32):
    """All full-mix descriptors for one window."""
    y16 = to16(y32)
    f = spectral(y32)
    yh, yp = librosa.effects.hpss(y16)
    f["perc_ratio"] = safe((yp ** 2).sum() / ((y16 ** 2).sum() + EPS))
    fr, oenv, onsets, beats = rhythm(y16)
    f.update(fr)
    C = cqt_low(yh)
    f.update(harmony(C, onsets, duration=len(y16) / SR))
    return f


# ------------------------------------------------------------------------------- stems ------------------------
def band_onsets(y16, lo, hi):
    S = np.abs(librosa.stft(y16, n_fft=1024, hop_length=HOP))
    fr = librosa.fft_frequencies(sr=SR, n_fft=1024)
    band = S[(fr >= lo) & (fr < hi)]
    env = np.maximum(0, np.diff(np.log1p(100 * band), axis=1)).sum(axis=0)
    env = env / (env.max() + EPS)
    on = librosa.onset.onset_detect(onset_envelope=env, sr=SR, hop_length=HOP, backtrack=False, delta=0.08, wait=2)
    return env, on, band


def drum_features(y32, mix_rms):
    y16 = to16(y32)
    f = {}
    f["drums_level"] = db(np.mean(y32 ** 2)) - mix_rms
    fr, oenv, onsets, beats = rhythm(y16, prefix="drums_")
    f.update(fr)
    dur = len(y16) / SR
    fps = SR / HOP
    kenv, kon, _ = band_onsets(y16, 30, 120)
    senv, son, _ = band_onsets(y16, 150, 400)
    henv, hon, _ = band_onsets(y16, 5000, 8000)
    f["kick_rate"] = safe(len(kon) / dur)
    f["snare_rate"] = safe(len(son) / dur)
    f["hat_rate"] = safe(len(hon) / dur)
    if len(kon) > 4:
        ioi = np.diff(kon) / fps
        f["kick_fast_share"] = safe((ioi < 0.16).mean())        # sixteenth notes above ~94 BPM: double-bass drumming
        f["kick_ioi_median"] = safe(np.median(ioi))
        f["kick_ioi_cv"] = safe(ioi.std() / (ioi.mean() + EPS))
        # longest run of fast kicks, in seconds
        run = best = 0.0
        for d in ioi:
            run = run + d if d < 0.16 else 0.0
            best = max(best, run)
        f["kick_fast_run"] = safe(best)
    else:
        f.update(kick_fast_share=0.0, kick_ioi_median=0.0, kick_ioi_cv=0.0, kick_fast_run=0.0)
    # blast beats: kick and snare both dense
    f["blast_index"] = safe(min(f["kick_rate"], f["snare_rate"]) / 8.0)
    S = np.abs(librosa.stft(y32, n_fft=2048, hop_length=1024)) ** 2
    fq = librosa.fft_frequencies(sr=32000, n_fft=2048)
    tot = S.sum() + EPS
    f["drums_low_share"] = safe(S[fq < 150].sum() / tot)
    f["drums_cymbal_share"] = safe(S[fq >= 5000].sum() / tot)
    # swing: position of off-beat onsets between beats (0.5 = straight, 0.67 = shuffle)
    if len(beats) > 4 and len(onsets) > 8:
        pos = []
        for a, b in zip(beats[:-1], beats[1:]):
            inner = onsets[(onsets > a + 1) & (onsets < b - 1)]
            pos.extend(((inner - a) / max(b - a, 1)).tolist())
        pos = np.array(pos)
        mid = pos[(pos > 0.35) & (pos < 0.8)]
        f["swing_pos"] = safe(np.median(mid)) if len(mid) > 3 else 0.5
        f["subdivision"] = safe(len(pos) / max(len(beats) - 1, 1))
    else:
        f["swing_pos"], f["subdivision"] = 0.5, 0.0
    return f


def _pitch_track(y16, fmin, fmax):
    f0, voiced, _ = librosa.pyin(y16, fmin=fmin, fmax=fmax, sr=SR, frame_length=2048, hop_length=512,
                                 resolution=0.25, fill_na=np.nan)
    return f0, voiced


def bass_features(y32, mix_rms):
    y16 = to16(y32)
    f = {"bass_level": db(np.mean(y32 ** 2)) - mix_rms}
    rms = librosa.feature.rms(y=y16, frame_length=2048, hop_length=512)[0]
    active = rms > max(0.1 * np.percentile(rms, 95), 1e-4)
    try:
        f0, voiced = _pitch_track(y16, 27.5, 220.0)
        n = min(len(f0), len(active))
        ok = voiced[:n] & active[:n]
        midi = librosa.hz_to_midi(f0[:n][ok])
    except Exception:
        midi = np.array([])
        ok = np.array([False])
    f["bass_voiced"] = safe(ok.mean()) if len(ok) else 0.0
    if len(midi) > 10:
        f["bass_pitch_med"] = safe(np.median(midi))
        f["bass_pitch_low"] = safe(np.percentile(midi, 5))
        f["bass_pitch_range"] = safe(np.percentile(midi, 95) - np.percentile(midi, 5))
        f["bass_note_rate"] = safe((np.abs(np.diff(np.round(midi))) >= 1).sum() / (len(y16) / SR))
    else:
        f.update(bass_pitch_med=0.0, bass_pitch_low=0.0, bass_pitch_range=0.0, bass_note_rate=0.0)
    fr, _, _, _ = rhythm(y16, prefix="bass_", n_beat_bins=0)
    f["bass_onset_rate"] = fr["bass_onset_rate"]
    return f


def guitar_features(y32, mix_rms):
    """The 'other' stem: in this music mostly guitars (rhythm and lead), sometimes keyboards."""
    y16 = to16(y32)
    f = {"gtr_level": db(np.mean(y32 ** 2)) - mix_rms}
    f.update(spectral(y32, prefix="gtr_"))
    for k in [k for k in f if k.startswith("gtr_mfcc") and k.endswith("_sd")]:
        del f[k]
    fr, oenv, onsets, beats = rhythm(y16, prefix="gtr_")
    f.update(fr)
    yh, yp = librosa.effects.hpss(y16)
    f["gtr_perc_ratio"] = safe((yp ** 2).sum() / ((y16 ** 2).sum() + EPS))    # palm-muted chug vs sustained chords
    C = cqt_low(y16)
    f.update(harmony(C, onsets, prefix="gtr_", duration=len(y16) / SR))
    # fast picking: amplitude modulation of the low-mid band between 8 and 20 Hz (tremolo picking, gallops)
    env = librosa.feature.rms(y=y16, frame_length=256, hop_length=64)[0]
    env = env - env.mean()
    spec = np.abs(np.fft.rfft(env * np.hanning(len(env)))) ** 2
    fq = np.fft.rfftfreq(len(env), d=64 / SR)
    f["gtr_trem_share"] = safe(spec[(fq >= 8) & (fq < 20)].sum() / (spec[(fq >= 0.5) & (fq < 20)].sum() + EPS))
    f["gtr_trem_peak_hz"] = safe(fq[(fq >= 4) & (fq < 20)][np.argmax(spec[(fq >= 4) & (fq < 20)])]) if len(env) > 64 else 0.0
    # lead guitar: frames where the register above E4 carries a large share of the energy and one pitch dominates it
    f.update(lead_features(C, len(y16) / SR))
    return f


def lead_features(C, duration):
    """Lead / melodic guitar activity from a C1-based constant-Q magnitude (hop 512 at 16 kHz)."""
    f = {}
    P = C ** 2
    hi = P[40:]                                   # E4 (MIDI 64) and above
    hi_share = hi.sum(axis=0) / (P.sum(axis=0) + EPS)
    peak = hi.max(axis=0) / (hi.sum(axis=0) + EPS)
    loud = P.sum(axis=0) > 0.05 * np.percentile(P.sum(axis=0), 95)
    lead = (hi_share > 0.35) & (peak > 0.2) & loud
    am = hi.argmax(axis=0)
    fps = SR / 512
    f["lead_share"] = safe(lead.mean())
    f["lead_hi_share"] = safe(hi_share[loud].mean()) if loud.any() else 0.0
    half = len(lead) // 2
    f["lead_share_w1"] = safe(lead[:half].mean()) if half else 0.0
    f["lead_share_w2"] = safe(lead[half:].mean()) if half else 0.0
    if lead.sum() > 15:
        notes = 64 + am[lead]
        f["lead_pitch_med"] = safe(np.median(notes))
        f["lead_pitch_range"] = safe(np.percentile(notes, 95) - np.percentile(notes, 5))
        both = lead[1:] & lead[:-1]
        moves = (am[1:] != am[:-1]) & both
        f["lead_note_rate"] = safe(moves.sum() / (both.sum() / fps + EPS))
        steps = np.abs(np.diff(am.astype(int)))[moves]
        f["lead_step_med"] = safe(np.median(steps)) if len(steps) else 0.0       # scalar runs ~1-2, arpeggios 3+
        run = best = 0
        for v in lead:
            run = run + 1 if v else 0
            best = max(best, run)
        f["lead_longest_run"] = safe(best / fps)
        pc = np.bincount(notes % 12, minlength=12).astype(float)
        pc /= pc.sum() + EPS
        f["lead_pc_entropy"] = safe(-(pc * np.log2(pc + EPS)).sum())
    else:
        f.update(lead_pitch_med=0.0, lead_pitch_range=0.0, lead_note_rate=0.0, lead_step_med=0.0,
                 lead_longest_run=0.0, lead_pc_entropy=0.0)
    return f


def vocal_features(y32, mix_rms):
    y16 = to16(y32)
    f = {"vox_level": db(np.mean(y32 ** 2)) - mix_rms}
    rms = librosa.feature.rms(y=y16, frame_length=2048, hop_length=512)[0]
    thr = max(0.15 * np.percentile(rms, 98), 2e-3)
    active = rms > thr
    f["vox_presence"] = safe(active.mean())
    keys = ["vox_pitched", "vox_pitch_med", "vox_pitch_range", "vox_high_share", "vox_low_share", "vox_wobble",
            "vox_flatness", "vox_centroid", "vox_note_rate"]
    if active.sum() < 30:
        f.update({k: 0.0 for k in keys})
        return f
    try:
        f0, voiced = _pitch_track(y16, 70.0, 1100.0)
        n = min(len(f0), len(active))
        act = active[:n]
        pitched = voiced[:n] & act
        f["vox_pitched"] = safe(pitched.sum() / (act.sum() + EPS))      # clean singing high, growls and screams low
        if pitched.sum() > 20:
            midi = librosa.hz_to_midi(f0[:n][pitched])
            f["vox_pitch_med"] = safe(np.median(midi))
            f["vox_pitch_range"] = safe(np.percentile(midi, 95) - np.percentile(midi, 5))
            f["vox_high_share"] = safe((midi >= 69).mean())             # at or above A4: high tenor, falsetto
            f["vox_low_share"] = safe((midi <= 50).mean())              # at or below D3: baritone and lower
            steps = np.abs(np.diff(midi))
            f["vox_wobble"] = safe(np.mean(steps[steps < 0.8])) if (steps < 0.8).any() else 0.0   # vibrato / slides
            f["vox_note_rate"] = safe((steps >= 0.8).sum() / (pitched.sum() * 512 / SR))
        else:
            f.update(vox_pitch_med=0.0, vox_pitch_range=0.0, vox_high_share=0.0, vox_low_share=0.0, vox_wobble=0.0,
                     vox_note_rate=0.0)
    except Exception:
        f.update({k: 0.0 for k in keys if k not in f})
    S = np.abs(librosa.stft(y16, n_fft=2048, hop_length=512))
    m = min(S.shape[1], len(active))
    Sa = S[:, :m][:, active[:m]]
    if Sa.shape[1] > 5:
        f["vox_flatness"] = safe(librosa.feature.spectral_flatness(S=Sa).mean())
        f["vox_centroid"] = safe(librosa.feature.spectral_centroid(S=Sa, sr=SR).mean())
    else:
        f["vox_flatness"], f["vox_centroid"] = 0.0, 0.0
    return f
