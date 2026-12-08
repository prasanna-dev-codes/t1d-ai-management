import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { ResearchWorkspace } from "./research-workspace";

it("reviews a mixed fixture meal before confirming it in the mock timeline", () => {
  render(<ResearchWorkspace />);
  fireEvent.click(screen.getByRole("button", { name: "Meals", exact: true }));
  expect(screen.getByRole("button", { name: "Confirm mock meal" })).toBeDisabled();
  for (const name of ["Synthetic steamed bowl", "Synthetic roasted bowl"]) {
    fireEvent.click(screen.getByRole("button", { name }));
    fireEvent.change(screen.getByLabelText("Weighed portion (g)"), { target: { value: "100" } });
    fireEvent.click(screen.getByRole("button", { name: "Add component" }));
  }
  expect(screen.getByText(/35.000 g carbohydrate/)).toBeInTheDocument();
  expect(screen.getByText(/Sodium is unavailable/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Confirm mock meal" }));
  expect(screen.getByText(/Mock meal 1 · 2 components/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Timeline", exact: true }));
  expect(screen.getByText(/Meal confirmed · Mock meal review/)).toBeInTheDocument();
});

it("requires explicit mock import commit and separates actual and planned entries", () => {
  render(<ResearchWorkspace />);
  fireEvent.click(screen.getByRole("button", { name: "CGM import", exact: true }));
  const commit = screen.getByRole("button", { name: "Commit mock import" });
  expect(commit).toBeDisabled();
  fireEvent.change(screen.getByLabelText("Fixture file"), { target: { files: [new File([], "example.csv")] } });
  expect(screen.getByRole("status")).toHaveTextContent("ambiguous timestamp");
  fireEvent.click(commit);
  expect(screen.getByText(/Import history/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Insulin log", exact: true }));
  fireEvent.click(screen.getByRole("button", { name: "Record mock event" }));
  fireEvent.change(screen.getByLabelText("Event type"), { target: { value: "Planned" } });
  fireEvent.click(screen.getByRole("button", { name: "Record mock event" }));
  fireEvent.click(screen.getByRole("button", { name: /Cancel plan/ }));
  fireEvent.click(screen.getByRole("button", { name: "Timeline", exact: true }));
  expect(screen.getByText(/Actual reported · Mock injection/)).toBeInTheDocument();
  expect(screen.getByText(/Cancelled plan/)).toBeInTheDocument();
});
