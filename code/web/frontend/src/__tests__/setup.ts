/**
 * Vitest 全局 setup（W2）：
 * 默认锁定 fixture 演示模式，保证 W1 全部回归用例语义不变；
 * HTTP provider 专项用例在用例内显式改写 localStorage 并动态导入 appStore。
 */
window.localStorage.setItem('provider-mode', 'fixture')
