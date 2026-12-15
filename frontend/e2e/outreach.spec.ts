import { test, expect } from "@playwright/test";
test("review, local delivery, rerun and reporting", async ({ page }) => {
  await page.goto("/");
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const reason = page.getByLabel("reasons");
  const level = page.getByLabel("levels");
  await expect(button("Review Ayesha Khan Attendance")).toBeVisible();
  await reason.selectOption("CGPA");
  await level.selectOption("High");
  await expect(page.locator("tbody tr")).toHaveCount(1);
  await button("Review Hamza Ali CGPA").click();
  const mail = page.getByLabel("Email message");
  await expect(mail).toHaveValue(/1.42/);
  await mail.fill((await mail.inputValue()) + " See you soon.");
  await button("Save edits").click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await button("Review Hamza Ali CGPA").click();
  await expect(mail).toHaveValue(/See you soon/);
  await button("Approve & send").click();
  await button("Sent history").click();
  await button("View Hamza Ali CGPA").click();
  await expect(mail).toHaveValue(/See you soon/);
  await button("Close").click();
  await button("At-risk students").click();
  await button("Review Ayesha Khan Attendance").click();
  await button("Reject").click();
  await expect(page.getByText("Rejected", { exact: true })).toBeVisible();
  await button("Run check").click();
  await expect(page.getByText("Skipped", { exact: true })).toHaveCount(2);
  await button("Settings").click();
  await page.getByLabel("Simulate on each check").selectOption("Login failure");
  await button("Save settings").click();
  await expect(page.getByText("Settings saved")).toBeVisible();
  await button("At-risk students").click();
  await button("Run check").click();
  await page.getByText(/login failed/).click();
  await expect(
    page.getByRole("heading", { name: "Reports", exact: true }),
  ).toBeVisible();
  await expect(page.getByText(/login failed/)).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await button("Menu").click();
  await button("Sent history").click();
  await button("View Hamza Ali CGPA").click();
  await expect(mail).toHaveValue(/See you soon/);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    390,
  );
});
