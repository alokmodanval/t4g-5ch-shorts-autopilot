import React from 'react';
import { AbsoluteFill, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { PaletteConfig } from '../Backdrop';
import { FONT_STACKS } from '../fonts';
import { BRollPlate, easeOutCubic, easeOutExpo, MinimalCard, MinimalHeadline } from '../MotionPrimitives';

export interface SceneVisualSpec {
  metric_from?: number;
  metric_to?: number;
  metric_unit?: string;
  metric_label?: string;
  stack_words?: string[];
  quote_text?: string;
  checklist_items?: string[];
  code_lines?: string[];
  highlight_line?: number;
  diff_old?: string[];
  diff_new?: string[];
  nodes?: string[];
  bars?: Array<{ label: string; value: number; color?: string }>;
  series?: Array<{ label: string; value: number }>;
  donut?: Array<{ label: string; value: number; color?: string }>;
  matrix_labels?: string[];
  split_left?: { title: string; value?: string; items?: string[] };
  split_right?: { title: string; value?: string; items?: string[] };
  formula?: string;
  sanskrit_verse?: string;
  padapatha?: string;
  capture_image?: string;
}

export interface StudioSceneData {
  id: string;
  primitive: string;
  headline: string;
  accent_mode: 'accent' | 'secondary' | 'success' | 'warning' | 'error';
  broll_key: string;
  illustrative: boolean;
  visual_spec: SceneVisualSpec;
}

function resolveColor(palette: PaletteConfig, mode?: string): string {
  if (mode === 'secondary') return palette.secondary;
  if (mode === 'success') return palette.success;
  if (mode === 'warning') return palette.warning;
  if (mode === 'error') return palette.error;
  if (mode === 'muted') return palette.textMuted;
  return palette.accent;
}

export const SceneRenderer: React.FC<{
  scene: StudioSceneData;
  palette: PaletteConfig;
  vertical: boolean;
  isFirst?: boolean;
}> = ({ scene, palette, vertical, isFirst = false }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const accent = resolveColor(palette, scene.accent_mode);
  const spec = scene.visual_spec || {};
  const pop = spring({ frame: isFirst ? frame + 6 : Math.max(0, frame - 4), fps, config: { damping: 16, stiffness: 155 } });
  const padTop = vertical ? 210 : 88;
  const padBottom = vertical ? 460 : 210;

  const renderInnerVisual = () => {
    switch (scene.primitive) {
      case 'kinetic_hook': {
        const val = Math.round(
          interpolate(frame, [10, 44], [spec.metric_from ?? 0, spec.metric_to ?? 96], {
            extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: easeOutExpo,
          })
        );
        return (
          <MinimalCard palette={palette} accentColor={accent} style={{ padding: vertical ? '56px 42px' : '54px 80px', textAlign: 'center', width: vertical ? 900 : 1200 }}>
            <div style={{ fontFamily: FONT_STACKS.mono, fontSize: vertical ? 118 : 136, fontWeight: 700, color: accent, letterSpacing: '-0.05em', lineHeight: 1 }}>
              {val}{spec.metric_unit ?? '%'}
            </div>
            <div style={{ fontFamily: FONT_STACKS.sans, fontSize: vertical ? 30 : 32, fontWeight: 700, color: palette.textMuted, marginTop: 22 }}>
              {spec.metric_label || (scene.illustrative ? 'Illustrative Example' : 'Measured Result')}
            </div>
          </MinimalCard>
        );
      }

      case 'kinetic_word_stack': {
        const words = (spec.stack_words && spec.stack_words.length >= 2) ? spec.stack_words.slice(0, 4) : scene.headline.split(/\s+/).slice(0, 4);
        return (
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 18, width: vertical ? 900 : 1200 }}>
            {words.map((w, i) => {
              const s = spring({ frame: Math.max(0, frame - i * 8), fps, config: { damping: 14, stiffness: 170 } });
              const c = i === words.length - 1 ? accent : palette.text;
              return (
                <div key={i} style={{ fontFamily: FONT_STACKS.display, fontSize: vertical ? 84 : 92, fontWeight: 800, color: c, letterSpacing: '-0.04em', lineHeight: 0.96, transform: `translateY(${(1 - s) * 28}px) scale(${0.92 + s * 0.08})`, opacity: isFirst && i === 0 ? Math.max(0.88, s) : s }}>
                  {w.toUpperCase()}
                </div>
              );
            })}
          </div>
        );
      }

      case 'quote_spotlight': {
        const words = (spec.quote_text || scene.headline).split(/\s+/).slice(0, 14);
        return (
          <MinimalCard palette={palette} accentColor={accent} style={{ padding: vertical ? '52px 44px' : '56px 74px', width: vertical ? 900 : 1320, textAlign: 'center' }}>
            <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'center', gap: 14 }}>
              {words.map((w, i) => {
                const rev = interpolate(frame, [i * 3, i * 3 + 10], [0.18, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
                return (
                  <span key={i} style={{ fontFamily: FONT_STACKS.hindi, fontSize: vertical ? 44 : 48, fontWeight: 800, color: rev > 0.85 && i % 4 === 2 ? accent : palette.text, opacity: rev }}>
                    {w}
                  </span>
                );
              })}
            </div>
          </MinimalCard>
        );
      }

      case 'animated_checklist': {
        const items = (spec.checklist_items && spec.checklist_items.length > 0) ? spec.checklist_items.slice(0, 4) : ['Signal Verified', 'Zero Noise UI', 'Audio-First Sync'];
        return (
          <MinimalCard palette={palette} accentColor={accent} style={{ padding: vertical ? '42px 36px' : '46px 56px', width: vertical ? 900 : 1260 }}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 22 }}>
              {items.map((item, i) => {
                const s = spring({ frame: Math.max(0, frame - i * 10), fps, config: { damping: 15, stiffness: 165 } });
                return (
                  <div key={i} style={{ display: 'flex', alignItems: 'center', gap: 22, padding: '18px 24px', borderRadius: 16, background: `${accent}12`, border: `1.5px solid ${accent}44`, transform: `translateX(${(1 - s) * 32}px)`, opacity: s }}>
                    <div style={{ width: 42, height: 42, borderRadius: '50%', background: accent, color: '#080B14', display: 'flex', alignItems: 'center', justifyContent: 'center', fontFamily: FONT_STACKS.mono, fontWeight: 800, fontSize: 22 }}>✓</div>
                    <div style={{ fontFamily: FONT_STACKS.sans, fontSize: vertical ? 28 : 30, fontWeight: 700, color: palette.text }}>{item}</div>
                  </div>
                );
              })}
            </div>
          </MinimalCard>
        );
      }

      case 'line_chart_anim': {
        const pts = (spec.series && spec.series.length >= 3) ? spec.series.slice(0, 5) : [{ label: 'S1', value: 22 }, { label: 'S2', value: 48 }, { label: 'S3', value: 76 }, { label: 'S4', value: 96 }];
        const maxV = Math.max(100, ...pts.map((p) => p.value));
        const W = 820, H = 320, pad = 54;
        const coords = pts.map((p, i) => ({
          x: pad + ((W - pad * 2) * i) / Math.max(1, pts.length - 1),
          y: pad + (H - pad * 2) * (1 - p.value / maxV),
          ...p,
        }));
        const dPath = coords.map((c, i) => `${i === 0 ? 'M' : 'L'} ${c.x} ${c.y}`).join(' ');
        const prog = interpolate(frame, [6, 52], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: easeOutExpo });
        const len = 1400;
        return (
          <MinimalCard palette={palette} accentColor={accent} style={{ padding: vertical ? '36px 28px' : '40px 48px', width: vertical ? 920 : 1280 }}>
            <svg width="100%" height={vertical ? 340 : 320} viewBox={`0 0 ${W} ${H}`}>
              <path d={dPath} fill="none" stroke={accent} strokeWidth="6" strokeLinecap="round" strokeLinejoin="round" strokeDasharray={len} strokeDashoffset={len * (1 - prog)} />
              {coords.map((c, i) => {
                const shown = prog >= i / Math.max(1, coords.length - 1);
                return shown ? (
                  <g key={i}>
                    <circle cx={c.x} cy={c.y} r="10" fill={palette.bgSecondary} stroke={accent} strokeWidth="4" />
                    <text x={c.x} y={H - 12} textAnchor="middle" fill={palette.textMuted} fontSize="20" fontFamily={FONT_STACKS.mono}>{c.label}</text>
                  </g>
                ) : null;
              })}
            </svg>
          </MinimalCard>
        );
      }

      case 'donut_telemetry': {
        const segs = (spec.donut && spec.donut.length >= 2) ? spec.donut.slice(0, 4) : [{ label: 'Visual', value: 45 }, { label: 'Audio', value: 35 }, { label: 'Sync', value: 20 }];
        const tot = Math.max(1, segs.reduce((a, b) => a + b.value, 0));
        const r = 126, circ = 2 * Math.PI * r;
        const fillRatio = interpolate(frame, [6, 48], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: easeOutExpo });
        const cols = [accent, palette.secondary, palette.success, palette.warning];
        let acc = 0;
        return (
          <MinimalCard palette={palette} accentColor={accent} style={{ padding: vertical ? '44px 36px' : '44px 56px', width: vertical ? 900 : 1240, display: 'flex', flexDirection: vertical ? 'column' : 'row', alignItems: 'center', justifyContent: 'space-around', gap: 36 }}>
            <svg width="320" height="320" viewBox="0 0 320 320">
              <circle cx="160" cy="160" r={r} fill="none" stroke={`${palette.textMuted}22`} strokeWidth="26" />
              {segs.map((s, i) => {
                const len = (s.value / tot) * circ * fillRatio;
                const dashOff = -acc * fillRatio;
                acc += (s.value / tot) * circ;
                return <circle key={i} cx="160" cy="160" r={r} fill="none" stroke={cols[i % cols.length]} strokeWidth="26" strokeDasharray={`${len} ${circ}`} strokeDashoffset={dashOff} transform="rotate(-90 160 160)" strokeLinecap="round" />;
              })}
              <text x="160" y="172" textAnchor="middle" fill={palette.text} fontSize="50" fontWeight="800" fontFamily={FONT_STACKS.mono}>{Math.round(fillRatio * 100)}%</text>
            </svg>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
              {segs.map((s, i) => (
                <div key={i} style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
                  <span style={{ width: 16, height: 16, borderRadius: 4, background: cols[i % cols.length] }} />
                  <span style={{ fontFamily: FONT_STACKS.sans, fontSize: 28, fontWeight: 700, color: palette.text }}>{s.label}: {s.value}%</span>
                </div>
              ))}
            </div>
          </MinimalCard>
        );
      }

      case 'orbital_atom': {
        const angle = (frame * 3.2) % 360;
        return (
          <MinimalCard palette={palette} accentColor={accent} style={{ padding: vertical ? '40px 28px' : '38px 56px', width: vertical ? 900 : 1200, display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
            <svg width="420" height="360" viewBox="0 0 420 360">
              {[0, 60, 120].map((rot, idx) => (
                <g key={idx} transform={`rotate(${rot} 210 180)`}>
                  <ellipse cx="210" cy="180" rx="165" ry="62" fill="none" stroke={idx === 0 ? accent : palette.secondary} strokeWidth="3.5" opacity="0.72" />
                  <circle cx={210 + 165 * Math.cos(((angle + idx * 90) * Math.PI) / 180)} cy={180 + 62 * Math.sin(((angle + idx * 90) * Math.PI) / 180)} r="10" fill={accent} />
                </g>
              ))}
              <circle cx="210" cy="180" r="24" fill={palette.warning} />
            </svg>
            {spec.formula && <div style={{ fontFamily: FONT_STACKS.mono, fontSize: 32, fontWeight: 700, color: accent, marginTop: 10 }}>{spec.formula}</div>}
          </MinimalCard>
        );
      }

      case 'wave_interference': {
        const phase = frame * 0.14;
        const makeWave = (freq: number, amp: number, shift: number) =>
          Array.from({ length: 48 }, (_, i) => {
            const x = 40 + i * 16;
            const y = 160 + Math.sin(i * freq + phase + shift) * amp;
            return `${i === 0 ? 'M' : 'L'} ${x} ${y.toFixed(1)}`;
          }).join(' ');
        return (
          <MinimalCard palette={palette} accentColor={accent} style={{ padding: vertical ? '40px 28px' : '42px 54px', width: vertical ? 920 : 1280, textAlign: 'center' }}>
            <svg width="100%" height="320" viewBox="0 0 840 320">
              <path d={makeWave(0.28, 70, 0)} fill="none" stroke={accent} strokeWidth="5" />
              <path d={makeWave(0.42, 48, 1.5)} fill="none" stroke={palette.secondary} strokeWidth="4" opacity="0.82" />
            </svg>
          </MinimalCard>
        );
      }

      case 'storybook_diorama': {
        const bob = Math.sin(frame * 0.08) * 14;
        return (
          <MinimalCard palette={palette} accentColor={palette.warning} style={{ padding: 0, width: vertical ? 900 : 1280, height: vertical ? 540 : 480, overflow: 'hidden', position: 'relative', background: 'linear-gradient(180deg, #0B162C 0%, #1D3557 100%)' }}>
            <svg width="100%" height="100%" viewBox="0 0 900 540">
              {[[120, 90], [260, 140], [430, 75], [640, 120], [790, 88]].map(([cx, cy], idx) => (
                <circle key={idx} cx={cx} cy={cy} r={4 + ((frame + idx * 9) % 18 < 9 ? 2 : 0)} fill="#FEF08A" opacity="0.88" />
              ))}
              <circle cx="710" cy="135" r="56" fill="#FDE68A" />
              <path d="M 0 430 Q 220 310 460 400 T 900 370 L 900 540 L 0 540 Z" fill="#134E4A" />
              <path d="M 0 470 Q 300 360 620 450 T 900 420 L 900 540 L 0 540 Z" fill="#0F766E" />
              <g transform={`translate(450, ${280 + bob})`}>
                <circle cx="0" cy="0" r="68" fill="#FBBF24" />
                <circle cx="-22" cy="-14" r="9" fill="#1E293B" />
                <circle cx="22" cy="-14" r="9" fill="#1E293B" />
                <path d="M -20 18 Q 0 36 20 18" stroke="#1E293B" strokeWidth="6" fill="none" strokeLinecap="round" />
              </g>
            </svg>
          </MinimalCard>
        );
      }

      case 'sacred_mandala': {
        const spin = frame * 0.45;
        const glow = 0.85 + Math.sin(frame * 0.16) * 0.15;
        return (
          <MinimalCard palette={palette} accentColor={palette.warning} style={{ padding: vertical ? '44px 32px' : '44px 64px', width: vertical ? 920 : 1320, textAlign: 'center' }}>
            <svg width="240" height="240" viewBox="0 0 240 240" style={{ display: 'block', margin: '0 auto 22px', transform: `rotate(${spin}deg) scale(${glow})` }}>
              {Array.from({ length: 12 }, (_, i) => (
                <ellipse key={i} cx="120" cy="60" rx="22" ry="54" fill={`${palette.warning}22`} stroke={palette.warning} strokeWidth="2.5" transform={`rotate(${i * 30} 120 120)`} />
              ))}
              <circle cx="120" cy="120" r="24" fill={palette.warning} />
            </svg>
            <div style={{ fontFamily: FONT_STACKS.hindi, fontSize: vertical ? 42 : 48, fontWeight: 800, color: palette.warning, lineHeight: 1.44 }}>
              {spec.sanskrit_verse || scene.headline}
            </div>
          </MinimalCard>
        );
      }

      case 'git_diff_refactor': {
        const oldLines = (spec.diff_old && spec.diff_old.length > 0) ? spec.diff_old.slice(0, 2) : ['static_slide(html)', 'speed_stretch(1.15)'];
        const newLines = (spec.diff_new && spec.diff_new.length > 0) ? spec.diff_new.slice(0, 2) : ['remotion_motion(scene)', 'gemini_live_audio(-14)'];
        const revealNew = interpolate(frame, [12, 30], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
        return (
          <MinimalCard palette={palette} accentColor={accent} style={{ padding: vertical ? '38px 30px' : '42px 52px', width: vertical ? 920 : 1320 }}>
            {oldLines.map((l, i) => (
              <div key={`o-${i}`} style={{ padding: '14px 20px', borderRadius: 12, background: `${palette.error}18`, borderLeft: `4px solid ${palette.error}`, fontFamily: FONT_STACKS.mono, fontSize: vertical ? 24 : 26, color: palette.error, marginBottom: 12 }}>- {l}</div>
            ))}
            <div style={{ opacity: revealNew, transform: `translateY(${(1 - revealNew) * 16}px)` }}>
              {newLines.map((l, i) => (
                <div key={`n-${i}`} style={{ padding: '14px 20px', borderRadius: 12, background: `${palette.success}1C`, borderLeft: `4px solid ${palette.success}`, fontFamily: FONT_STACKS.mono, fontSize: vertical ? 24 : 26, fontWeight: 700, color: palette.success, marginBottom: 12 }}>+ {l}</div>
              ))}
            </div>
          </MinimalCard>
        );
      }

      case 'odometer_caliper': {
        const val = Math.round(interpolate(frame, [8, 52], [spec.metric_from ?? 0, spec.metric_to ?? 94], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: easeOutExpo }));
        const barW = interpolate(frame, [8, 52], [8, 92], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: easeOutExpo });
        return (
          <MinimalCard palette={palette} accentColor={accent} style={{ padding: vertical ? '48px 40px' : '46px 64px', width: vertical ? 900 : 1220 }}>
            <div style={{ fontFamily: FONT_STACKS.mono, fontSize: 22, color: palette.textMuted, fontWeight: 600 }}>{spec.metric_label || 'Telemetry Scale'}</div>
            <div style={{ fontFamily: FONT_STACKS.mono, fontSize: vertical ? 110 : 124, fontWeight: 700, color: accent, margin: '18px 0 26px', lineHeight: 1 }}>{val}{spec.metric_unit ?? '%'}</div>
            <div style={{ height: 22, borderRadius: 11, background: `${palette.textMuted}22`, overflow: 'hidden' }}>
              <div style={{ width: `${barW}%`, height: '100%', background: `linear-gradient(90deg, ${palette.secondary}, ${accent})`, borderRadius: 11 }} />
            </div>
          </MinimalCard>
        );
      }

      case 'code_spotlight': {
        const lines = (spec.code_lines && spec.code_lines.length > 0) ? spec.code_lines.slice(0, 5) : ['const director = createStoryboard();', 'await synthesizeVoiceover(chunks);', 'await qaGate.verify(mp4);'];
        const activeIdx = Math.min(lines.length - 1, Math.max(0, spec.highlight_line ?? Math.floor((frame / 28) % lines.length)));
        return (
          <MinimalCard palette={palette} accentColor={accent} style={{ padding: vertical ? '36px 32px' : '40px 50px', width: vertical ? 920 : 1320 }}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
              {lines.map((line, i) => (
                <div key={i} style={{ display: 'flex', gap: 18, padding: '14px 20px', borderRadius: 14, background: i === activeIdx ? `${accent}1A` : 'transparent', borderLeft: i === activeIdx ? `4px solid ${accent}` : '4px solid transparent', opacity: i === activeIdx ? 1 : 0.28 }}>
                  <span style={{ fontFamily: FONT_STACKS.mono, fontSize: 18, color: palette.textMuted }}>0{i + 1}</span>
                  <span style={{ fontFamily: FONT_STACKS.mono, fontSize: vertical ? 24 : 26, fontWeight: i === activeIdx ? 700 : 500, color: i === activeIdx ? palette.text : palette.textMuted }}>{line}</span>
                </div>
              ))}
            </div>
          </MinimalCard>
        );
      }

      case 'packet_flow': {
        const nodes = (spec.nodes && spec.nodes.length >= 3) ? spec.nodes.slice(0, 4) : ['Signal', 'Director', 'Motion', 'Master'];
        const pulse = (frame * 0.025) % 1;
        return (
          <MinimalCard palette={palette} accentColor={accent} style={{ padding: vertical ? '44px 32px' : '50px 52px', width: vertical ? 920 : 1440 }}>
            <svg width="100%" height={vertical ? 340 : 250} viewBox={vertical ? '0 0 820 340' : '0 0 1320 250'}>
              {nodes.map((label, i) => {
                const x = vertical ? (i % 2 === 0 ? 190 : 620) : (165 + i * 330);
                const y = vertical ? (i < 2 ? 95 : 245) : 125;
                const nx = vertical ? ((i + 1) % 2 === 0 ? 190 : 620) : (165 + (i + 1) * 330);
                const ny = vertical ? ((i + 1) < 2 ? 95 : 245) : 125;
                const activeNode = Math.floor((frame / 18) % nodes.length) === i;
                return (
                  <g key={i}>
                    {i < nodes.length - 1 && (
                      <>
                        <line x1={x} y1={y} x2={nx} y2={ny} stroke={palette.cardBorder} strokeWidth="4" />
                        <circle cx={x + (nx - x) * pulse} cy={y + (ny - y) * pulse} r="8" fill={accent} />
                      </>
                    )}
                    <rect x={x - 135} y={y - 46} width="270" height="92" rx="20" fill={palette.bgSecondary} stroke={activeNode ? accent : palette.cardBorder} strokeWidth={activeNode ? 3.5 : 2} />
                    <text x={x} y={y + 8} textAnchor="middle" fill={activeNode ? accent : palette.text} fontSize="24" fontWeight="700" fontFamily={FONT_STACKS.sans}>{label}</text>
                  </g>
                );
              })}
            </svg>
          </MinimalCard>
        );
      }

      case 'benchmark_race': {
        const bars = (spec.bars && spec.bars.length > 0) ? spec.bars.slice(0, 4) : [{ label: 'Before', value: 36, color: 'muted' }, { label: 'New', value: 94, color: 'accent' }];
        const maxVal = Math.max(100, ...bars.map((b) => Number(b.value) || 0));
        return (
          <MinimalCard palette={palette} accentColor={accent} style={{ padding: vertical ? '44px 36px' : '46px 56px', width: vertical ? 920 : 1380 }}>
            <div style={{ fontFamily: FONT_STACKS.mono, fontSize: 18, color: palette.textMuted, fontWeight: 700, marginBottom: 22 }}>
              {scene.illustrative ? 'Illustrative Comparison' : 'Measured Python Comparison'}
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 26 }}>
              {bars.map((bar, idx) => {
                const animPct = interpolate(frame, [8 + idx * 7, 44 + idx * 7], [0, Math.max(4, (bar.value / maxVal) * 100)], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: easeOutExpo });
                const c = resolveColor(palette, bar.color || (idx === bars.length - 1 ? 'accent' : 'secondary'));
                return (
                  <div key={idx}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 10 }}>
                      <span style={{ fontFamily: FONT_STACKS.sans, fontSize: vertical ? 26 : 28, fontWeight: 700, color: palette.text }}>{bar.label}</span>
                      <span style={{ fontFamily: FONT_STACKS.mono, fontSize: vertical ? 26 : 28, fontWeight: 700, color: c }}>{bar.value}%</span>
                    </div>
                    <div style={{ height: 28, borderRadius: 14, background: `${palette.textMuted}20`, overflow: 'hidden' }}>
                      <div style={{ width: `${animPct}%`, height: '100%', background: c, borderRadius: 14 }} />
                    </div>
                  </div>
                );
              })}
            </div>
          </MinimalCard>
        );
      }

      case 'attention_matrix': {
        const labels = (spec.matrix_labels && spec.matrix_labels.length >= 3) ? spec.matrix_labels.slice(0, 4) : ['T1', 'T2', 'T3', 'T4'];
        const activeCell = Math.floor((frame / 10) % (labels.length * labels.length));
        return (
          <MinimalCard palette={palette} accentColor={accent} style={{ padding: vertical ? '40px 36px' : '42px 54px', width: vertical ? 840 : 960, textAlign: 'center' }}>
            <div style={{ display: 'grid', gridTemplateColumns: `repeat(${labels.length}, 1fr)`, gap: 14 }}>
              {labels.flatMap((rL, r) =>
                labels.map((cL, c) => {
                  const visible = c <= r;
                  const weight = visible ? ((r + 1) * (c + 2)) / (labels.length * (labels.length + 1)) : 0.06;
                  const lit = r * labels.length + c === activeCell;
                  return (
                    <div key={`${r}-${c}`} style={{ height: vertical ? 110 : 96, borderRadius: 16, background: visible ? `${accent}${Math.round((0.18 + weight * 0.65) * 255).toString(16).padStart(2, '0')}` : `${palette.textMuted}12`, border: lit ? `2.5px solid ${accent}` : `1px solid ${palette.cardBorder}`, display: 'flex', flexDirection: 'column', justifyContent: 'center', alignItems: 'center' }}>
                      <span style={{ fontFamily: FONT_STACKS.mono, fontSize: 16, fontWeight: 700, color: palette.text }}>{visible ? weight.toFixed(2) : '—'}</span>
                      <span style={{ fontFamily: FONT_STACKS.mono, fontSize: 12, color: palette.textMuted }}>{rL}→{cL}</span>
                    </div>
                  );
                })
              )}
            </div>
          </MinimalCard>
        );
      }

      case 'vision_scanner': {
        const scanY = interpolate((frame % 60) / 60, [0, 0.5, 1], [12, 82, 12], { easing: easeOutCubic });
        return (
          <MinimalCard palette={palette} accentColor={accent} style={{ position: 'relative', width: vertical ? 900 : 1240, height: vertical ? 540 : 480, overflow: 'hidden', padding: 0, background: '#080B14' }}>
            {spec.capture_image ? (
              <Img src={staticFile(spec.capture_image)} style={{ width: '100%', height: '100%', objectFit: 'cover', opacity: 0.78 }} />
            ) : (
              <BRollPlate brollKey={scene.broll_key} opacity={0.78} tint="#080B14" />
            )}
            <div style={{ position: 'absolute', left: '16%', right: '16%', top: `${Math.min(62, scanY * 0.68)}%`, height: 150, border: `3px solid ${accent}`, borderRadius: 18, boxShadow: `0 0 32px ${accent}55` }} />
            <div style={{ position: 'absolute', left: 0, right: 0, top: `${scanY}%`, height: 3, background: accent }} />
          </MinimalCard>
        );
      }

      case 'nested_funnel': {
        const nodes = (spec.nodes && spec.nodes.length >= 3) ? spec.nodes.slice(0, 3) : ['Input', 'Hidden', 'Output'];
        return (
          <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', width: vertical ? 880 : 1200, height: vertical ? 560 : 500, position: 'relative' }}>
            {nodes.map((lbl, i) => {
              const size = (vertical ? 460 : 440) - i * 110;
              const s = spring({ frame: Math.max(0, frame - i * 8), fps, config: { damping: 14, stiffness: 130 } });
              const c = [palette.secondary, accent, palette.success][i % 3];
              return (
                <div key={i} style={{ position: 'absolute', width: size, height: size, borderRadius: '50%', border: `3px solid ${c}`, background: `${c}14`, transform: `scale(${s})`, display: 'flex', alignItems: 'flex-start', justifyContent: 'center', paddingTop: 22 }}>
                  <span style={{ fontFamily: FONT_STACKS.sans, fontSize: 22, fontWeight: 700, color: palette.text }}>{lbl}</span>
                </div>
              );
            })}
          </div>
        );
      }

      case 'split_vs': {
        const left = spec.split_left || { title: 'Before', value: 'Static', items: ['Single template', 'Flat voice'] };
        const right = spec.split_right || { title: 'After', value: 'Studio', items: ['22 templates', 'Gemini voice'] };
        return (
          <div style={{ display: 'flex', flexDirection: vertical ? 'column' : 'row', gap: 28, width: vertical ? 900 : 1440 }}>
            {[{ side: left, c: palette.error }, { side: right, c: palette.success }].map(({ side, c }, idx) => (
              <MinimalCard key={idx} palette={palette} accentColor={c} style={{ flex: 1, padding: vertical ? '34px 32px' : '40px 44px' }}>
                <div style={{ fontFamily: FONT_STACKS.mono, fontSize: 18, fontWeight: 700, color: c }}>{side.title}</div>
                {side.value && <div style={{ fontFamily: FONT_STACKS.display, fontSize: vertical ? 36 : 42, fontWeight: 800, color: palette.text, margin: '10px 0 18px' }}>{side.value}</div>}
                {(side.items || []).slice(0, 3).map((item, j) => <div key={j} style={{ fontFamily: FONT_STACKS.sans, fontSize: 24, color: palette.textMuted, marginTop: 10 }}>• {item}</div>)}
              </MinimalCard>
            ))}
          </div>
        );
      }

      case 'math_derivation': {
        return (
          <MinimalCard palette={palette} accentColor={accent} style={{ padding: vertical ? '54px 36px' : '56px 72px', width: vertical ? 920 : 1360, textAlign: 'center' }}>
            <div style={{ fontFamily: FONT_STACKS.mono, fontSize: vertical ? 44 : 58, fontWeight: 700, color: accent, letterSpacing: '-0.02em', lineHeight: 1.35 }}>
              {spec.formula || 'F = m · a   |   E = mc²'}
            </div>
          </MinimalCard>
        );
      }

      case 'dharma_mantra': {
        return (
          <MinimalCard palette={palette} accentColor={palette.warning} style={{ padding: vertical ? '48px 36px' : '52px 72px', width: vertical ? 920 : 1380, textAlign: 'center' }}>
            <div style={{ fontFamily: FONT_STACKS.hindi, fontSize: vertical ? 44 : 52, fontWeight: 800, color: palette.warning, lineHeight: 1.48 }}>
              {spec.sanskrit_verse || scene.headline}
            </div>
            {spec.padapatha && <div style={{ fontFamily: FONT_STACKS.hindi, fontSize: vertical ? 26 : 28, color: palette.textMuted, marginTop: 26 }}>{spec.padapatha}</div>}
          </MinimalCard>
        );
      }

      case 'broll_plate':
      default: {
        return (
          <MinimalCard palette={palette} accentColor={accent} style={{ position: 'relative', width: vertical ? 900 : 1360, height: vertical ? 540 : 500, overflow: 'hidden', padding: 0, background: '#080B14', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
            <BRollPlate brollKey={scene.broll_key} opacity={0.76} tint="#080B14" />
            <div style={{ position: 'relative', zIndex: 4, textAlign: 'center', padding: '0 40px' }}>
              <div style={{ fontFamily: FONT_STACKS.display, fontSize: vertical ? 52 : 62, fontWeight: 800, color: '#F8FAFC', textShadow: '0 6px 28px rgba(0,0,0,0.75)' }}>
                {spec.metric_label || scene.headline}
              </div>
            </div>
          </MinimalCard>
        );
      }
    }
  };

  return (
    <AbsoluteFill style={{ paddingTop: padTop, paddingBottom: padBottom, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: vertical ? 72 : 44, opacity: Math.max(0.78, Math.min(1, pop)), transform: `scale(${0.96 + 0.04 * pop})` }}>
      <MinimalHeadline headline={scene.headline} palette={palette} accent={accent} vertical={vertical} isFirst={isFirst} />
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', width: '100%' }}>
        {renderInnerVisual()}
      </div>
    </AbsoluteFill>
  );
};
