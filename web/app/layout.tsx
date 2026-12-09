import type { Metadata } from 'next';
import './globals.css';
export const metadata: Metadata = {
  title: 'TikTok Studio — подготовка и загрузка видео',
  description: 'Подготовьте видео, проверьте параметры и отправьте в TikTok. Обработка в браузере, без установки программ.',
  icons: {icon:'/favicon.svg'}
};
export default function RootLayout({children}: Readonly<{children:React.ReactNode}>) {
  return <html lang="ru"><body>{children}</body></html>;
}
