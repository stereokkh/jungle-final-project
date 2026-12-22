import { useEffect } from 'react';

/**
 * Tab 초점 규칙 — 모든 페이지에 한 번에 적용한다 (App에서 한 번만 붙임).
 * 기준: 낭독기가 순서대로 읽어 주는, 실제로 쓸 수 있는 것만 Tab으로 선택된다.
 *  1) 아직 동작하지 않는 칸(aria-disabled="true", 예: "준비 중" 메뉴)은 Tab에서 뺀다.
 *     낭독기 읽기 모드에서는 "(준비 중)"으로 그대로 읽힌다.
 *  2) 낭독기에서 숨긴 영역(aria-hidden="true") 안의 버튼·입력칸은 Tab에서 뺀다.
 *     (읽히지 않는데 초점만 가면 "이름 없는 버튼"이 되기 때문)
 *  3) 대화 상자(aria-modal="true")가 열려 있으면 그 바깥 전부를 inert로 막는다.
 *     Tab과 낭독기 읽기 둘 다 대화 상자 안에서만 돈다. 닫히면 원래대로 푼다.
 *  4) tabindex가 1 이상이면 화면 순서를 깨므로 0으로 돌린다.
 * 페이지에서 새 부품을 만들 때는 위 표시(aria-disabled / aria-hidden / aria-modal)만 붙이면 된다.
 */
const FOCUSABLE = 'a[href],button,input,select,textarea,[tabindex]';
const MARK = 'data-focus-guard'; // 이 부품이 바꾼 것만 되돌리려고 붙이는 표시

function apply() {
  // 1)·2)·4)
  document.querySelectorAll<HTMLElement>(FOCUSABLE).forEach((el) => {
    const off = el.getAttribute('aria-disabled') === 'true' || el.closest('[aria-hidden="true"]');
    if (off) {
      if (el.getAttribute('tabindex') !== '-1') {
        el.setAttribute(MARK, el.getAttribute('tabindex') ?? '');
        el.setAttribute('tabindex', '-1');
      }
    } else if (el.hasAttribute(MARK)) {
      const old = el.getAttribute(MARK);
      if (!old) el.removeAttribute('tabindex');
      else el.setAttribute('tabindex', old);
      el.removeAttribute(MARK);
    }
    if (el.tabIndex > 0) el.setAttribute('tabindex', '0');
  });

  // 3) 열린 대화 상자 바깥 막기
  document.querySelectorAll<HTMLElement>('[data-focus-guard-inert]').forEach((el) => {
    el.inert = false;
    el.removeAttribute('data-focus-guard-inert');
  });
  const dialogs = document.querySelectorAll<HTMLElement>('[aria-modal="true"]');
  const dialog = dialogs[dialogs.length - 1]; // 겹치면 맨 위 것
  if (!dialog) return;
  for (let node: HTMLElement | null = dialog; node && node !== document.body; node = node.parentElement) {
    for (const sib of node.parentElement?.children ?? []) {
      if (sib === node || sib.contains(dialog) || sib.matches('script,[aria-live]') || sib.querySelector('[aria-live]')) continue;
      if (sib instanceof HTMLElement && !sib.inert) {
        sib.inert = true;
        sib.setAttribute('data-focus-guard-inert', '');
      }
    }
  }
}

export default function FocusOrderGuard() {
  useEffect(() => {
    let queued = false;
    const run = () => {
      if (queued) return;
      queued = true;
      // requestAnimationFrame은 화면이 그려지지 않는 창(숨은 탭)에서 멈추므로 타이머로 모아서 한 번만 실행
      setTimeout(() => {
        queued = false;
        apply();
      }, 0);
    };
    run();
    // 화면이 바뀔 때마다(페이지 이동, 메뉴·대화 상자 열기) 다시 적용
    const mo = new MutationObserver(run);
    mo.observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['aria-disabled', 'aria-hidden', 'aria-modal', 'tabindex'] });
    return () => mo.disconnect();
  }, []);
  return null;
}
