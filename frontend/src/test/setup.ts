import "@testing-library/jest-dom/vitest";
import { cleanup, configure } from "@testing-library/react";
import { afterEach } from "vitest";

afterEach(cleanup);
// The editor-page tests render all six coordinated views; under a full parallel run a render can
// take longer than Testing Library's default 1 s wait, which made findBy/waitFor flaky.
configure({ asyncUtilTimeout: 5000 });

class ResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver = ResizeObserver;

const canvasContextStub = {
  setTransform() {}, clearRect() {}, save() {}, restore() {}, translate() {}, scale() {},
  beginPath() {}, moveTo() {}, lineTo() {}, closePath() {}, fill() {}, fillRect() {}, drawImage() {}, stroke() {}, arc() {},
  bezierCurveTo() {}, quadraticCurveTo() {},
  globalAlpha: 1, fillStyle: "", strokeStyle: "", lineWidth: 1,
} as unknown as CanvasRenderingContext2D;
HTMLCanvasElement.prototype.getContext = (() => canvasContextStub) as unknown as typeof HTMLCanvasElement.prototype.getContext;
