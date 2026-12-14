import React from 'react';
import { staticFile } from 'remotion';

export const StudioFonts: React.FC = () => {
  const css = `
    @font-face {
      font-family: 'Inter';
      src: url('${staticFile('fonts/Inter-Regular.ttf')}') format('truetype');
      font-weight: 400;
    }
    @font-face {
      font-family: 'Inter';
      src: url('${staticFile('fonts/Inter-Bold.ttf')}') format('truetype');
      font-weight: 700;
    }
    @font-face {
      font-family: 'Inter';
      src: url('${staticFile('fonts/Inter-ExtraBold.ttf')}') format('truetype');
      font-weight: 800;
    }
    @font-face {
      font-family: 'Space Grotesk';
      src: url('${staticFile('fonts/SpaceGrotesk-Bold.ttf')}') format('truetype');
      font-weight: 700;
    }
    @font-face {
      font-family: 'JetBrains Mono';
      src: url('${staticFile('fonts/JetBrainsMono-Medium.ttf')}') format('truetype');
      font-weight: 500;
    }
    @font-face {
      font-family: 'JetBrains Mono';
      src: url('${staticFile('fonts/JetBrainsMono-Bold.ttf')}') format('truetype');
      font-weight: 700;
    }
    @font-face {
      font-family: 'Noto Sans Devanagari';
      src: url('${staticFile('fonts/NotoSansDevanagari-Regular.ttf')}') format('truetype');
      font-weight: 400;
    }
    @font-face {
      font-family: 'Noto Sans Devanagari';
      src: url('${staticFile('fonts/NotoSansDevanagari-Bold.ttf')}') format('truetype');
      font-weight: 700;
    }
    @font-face {
      font-family: 'Noto Sans Devanagari';
      src: url('${staticFile('fonts/NotoSansDevanagari-ExtraBold.ttf')}') format('truetype');
      font-weight: 800;
    }
  `;
  return <style>{css}</style>;
};

export const FONT_STACKS = {
  display: "'Space Grotesk', 'Inter', 'Noto Sans Devanagari', sans-serif",
  sans: "'Inter', 'Noto Sans Devanagari', sans-serif",
  hindi: "'Noto Sans Devanagari', 'Inter', sans-serif",
  mono: "'JetBrains Mono', monospace",
} as const;
