import React from 'react';
import { AbsoluteFill } from 'remotion';
import { PaletteConfig } from './Backdrop';
import { FONT_STACKS, StudioFonts } from './fonts';

export interface ThumbnailProps {
  channelName: string;
  headline: string;
  subline: string;
  palette: PaletteConfig;
}

export const StudioThumbnail: React.FC<ThumbnailProps> = ({ channelName, headline, subline, palette }) => {
  return (
    <AbsoluteFill
      style={{
        background: '#080B14',
        overflow: 'hidden',
        padding: 72,
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'center',
      }}
    >
      <StudioFonts />
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background: `radial-gradient(circle at 82% 45%, ${palette.accent}33 0%, transparent 48%),
                       radial-gradient(circle at 18% 85%, ${palette.secondary}26 0%, transparent 46%)`,
        }}
      />
      <div
        style={{
          position: 'absolute',
          inset: 0,
          backgroundImage: `linear-gradient(to right, rgba(248,250,252,0.045) 1px, transparent 1px),
                            linear-gradient(to bottom, rgba(248,250,252,0.045) 1px, transparent 1px)`,
          backgroundSize: '48px 48px',
        }}
      />
      <div style={{ position: 'relative', zIndex: 2, maxWidth: 1080 }}>
        <div
          style={{
            display: 'inline-block',
            padding: '10px 24px',
            borderRadius: 12,
            background: '#0F172A',
            border: `2px solid ${palette.accent}`,
            fontFamily: FONT_STACKS.mono,
            fontSize: 24,
            fontWeight: 700,
            color: palette.accent,
            marginBottom: 28,
          }}
        >
          {channelName.toUpperCase()}
        </div>
        <div
          style={{
            fontFamily: FONT_STACKS.display,
            fontSize: 84,
            fontWeight: 800,
            lineHeight: 1.08,
            letterSpacing: '-0.03em',
            color: '#F8FAFC',
            textShadow: '0 8px 32px rgba(0,0,0,0.8)',
          }}
        >
          {headline}
        </div>
        <div
          style={{
            fontFamily: FONT_STACKS.sans,
            fontSize: 36,
            fontWeight: 700,
            color: '#E2E8F0',
            marginTop: 22,
          }}
        >
          {subline}
        </div>
      </div>
    </AbsoluteFill>
  );
};
