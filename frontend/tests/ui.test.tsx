import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";

import {
  AiBoundaryNote,
  ErrorBanner,
  PriorityChip,
  ScoreBar,
  ScoreGauge,
  SeverityChip,
  StatCard,
  StatusChip,
} from "@/components/ui";

describe("ui components", () => {
  it("renders the priority chip with its label", () => {
    render(<PriorityChip priority="HIGH" />);
    expect(screen.getByText("HIGH")).toBeInTheDocument();
  });

  it("uppercases severity labels", () => {
    render(<SeverityChip severity="critical" />);
    expect(screen.getByText("CRITICAL")).toBeInTheDocument();
  });

  it("humanizes finding statuses", () => {
    render(<StatusChip status="under_review" />);
    expect(screen.getByText("under review")).toBeInTheDocument();
  });

  it("renders a stat card with label, value and hint", () => {
    render(<StatCard label="Findings" value={42} hint="potential gaps" />);
    expect(screen.getByText("Findings")).toBeInTheDocument();
    expect(screen.getByText("42")).toBeInTheDocument();
    expect(screen.getByText("potential gaps")).toBeInTheDocument();
  });

  it("shows the error banner message", () => {
    render(<ErrorBanner message="Backend unreachable" />);
    expect(screen.getByText("Backend unreachable")).toBeInTheDocument();
  });

  it("clamps the score gauge into 0..100", () => {
    const { container } = render(<ScoreGauge score={142} />);
    expect(container.textContent).toContain("100");
  });

  it("renders the score bar for any numeric input", () => {
    const { container } = render(<ScoreBar score={86} />);
    expect(container.querySelector("div")).toBeInTheDocument();
  });

  it("defaults the AI-boundary note to the human-in-the-loop wording", () => {
    render(<AiBoundaryNote />);
    expect(screen.getByText(/not a legal conclusion/i)).toBeInTheDocument();
  });
});
