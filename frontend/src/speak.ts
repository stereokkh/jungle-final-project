/** 브라우저에 든 목소리(TTS)로 읽는다. 돌려주는 함수를 부르면 바로 멈춘다(그때는 onEnd를 부르지 않는다).
 *  [AI 연결] 진짜 목소리 파일이 오면 이 함수 안만 <audio> 재생으로 바꾼다.
 *  ok가 false면 목소리를 낼 수 없었다는 뜻이다 */
export function speak(text: string, onEnd: (ok: boolean) => void) {
  let done = false;
  let started = false;
  const finish = (ok: boolean) => {
    if (done) return;
    done = true;
    clearTimeout(limit);
    onEnd(ok);
  };
  // 끝났다는 신호가 안 오는 브라우저가 있어, 글자 수로 잡은 시간이 지나면 끝난 것으로 본다
  const limit = setTimeout(() => {
    window.speechSynthesis?.cancel();
    finish(started);
  }, 5000 + text.length * 300);

  if ('speechSynthesis' in window) {
    const voice = new SpeechSynthesisUtterance(text);
    voice.lang = 'ko-KR';
    voice.onstart = () => {
      started = true;
    };
    voice.onend = () => finish(started); // 소리를 내지 않고 끝났다고만 하는 브라우저가 있다
    voice.onerror = () => finish(false);
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(voice);
  } else {
    setTimeout(() => finish(false));
  }

  return () => {
    if (done) return;
    done = true;
    clearTimeout(limit);
    window.speechSynthesis?.cancel();
  };
}
