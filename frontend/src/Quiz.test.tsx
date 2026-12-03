// @vitest-environment jsdom
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test } from "vitest";
import Quiz from "./Quiz";
import { quizzes } from "./knowledge-data";

afterEach(cleanup);

const TRACKS = Object.keys(quizzes);
const FIRST = TRACKS[0];
const answerName = (index: number, options: string[]) => `${String.fromCharCode(65 + index)} ${options[index]}`;

test("provides at least four tracks with at least seven questions each, all well formed", () => {
  expect(TRACKS.length).toBeGreaterThanOrEqual(4);
  for (const track of TRACKS) {
    expect(quizzes[track].length, track).toBeGreaterThanOrEqual(7);
    for (const question of quizzes[track]) {
      expect(question.options.length).toBeGreaterThanOrEqual(3);
      expect(question.correct).toBeGreaterThanOrEqual(0);
      expect(question.correct).toBeLessThan(question.options.length);
      expect(question.explanation.length).toBeGreaterThan(20);
    }
  }
});

test("requires every answer, grades the selected track, and resets on track change", async () => {
  const user = userEvent.setup();
  const count = quizzes[FIRST].length;
  render(<Quiz />);
  const grade = screen.getByRole("button", { name: `Check all ${count} answers` });
  expect(grade.hasAttribute("disabled")).toBe(true);
  for (const question of quizzes[FIRST]) {
    const article = screen.getByRole("heading", { name: question.prompt }).closest("article");
    if (!article) throw new Error("Question container is missing");
    await user.click(within(article).getByRole("button", { name: answerName(question.correct, question.options) }));
  }
  await user.click(grade);
  expect(screen.getByRole("status").textContent).toContain(`${count} / ${count} correct`);
  await user.click(screen.getByRole("button", { name: TRACKS[1] }));
  expect(screen.queryByRole("status")).toBeNull();
  expect(screen.getByRole("button", { name: `Check all ${quizzes[TRACKS[1]].length} answers` }).hasAttribute("disabled")).toBe(true);
});

test("does not grant credit for an incorrect answer", async () => {
  const user = userEvent.setup();
  render(<Quiz />);
  for (const question of quizzes[FIRST]) {
    const wrong = (question.correct + 1) % question.options.length;
    const article = screen.getByRole("heading", { name: question.prompt }).closest("article");
    if (!article) throw new Error("Question container is missing");
    await user.click(within(article).getByRole("button", { name: answerName(wrong, question.options) }));
  }
  await user.click(screen.getByRole("button", { name: `Check all ${quizzes[FIRST].length} answers` }));
  expect(screen.getByRole("status").textContent).toContain(`0 / ${quizzes[FIRST].length} correct`);
});
