import { test, expect } from "@playwright/test";
test("review, local delivery, rerun and reporting", async ({ page }) => {
  await page.goto("/");
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const reason = page.getByLabel("reasons");
  const level = page.getByLabel("levels");
  await expect(button("Review Ayesha Khan Attendance")).toBeVisible();
  await button("Send all (13)").click();
  await expect(page.getByRole("dialog")).toContainText(
    "13 emails for 11 students",
  );
  await expect(page.locator("dialog details")).toHaveCount(13);
  await page.locator("dialog summary").first().click();
  await expect(page.locator("dialog details").first()).toContainText("54%");
  await button("Cancel").click();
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
  await page.getByRole("button", { name: /Draft review/ }).click();
  await reason.selectOption("Behaviour");
  await button("Send filtered (4)").click();
  await button("Approve & send 4").click();
  await expect(button("Send filtered (0)")).toBeDisabled();
  await reason.selectOption("");
  await button("Send all (7)").click();
  await button("Approve & send 7").click();
  await expect(page.getByText("No drafts awaiting review")).toBeVisible();
  await button("Settings").click();
  const mode = page.getByLabel("Delivery mode");
  await mode.selectOption("weekly");
  await page.getByLabel("Send day").selectOption("3");
  await page.getByLabel(/Daily check/).fill("23:59");
  page.once("dialog", (d) => d.accept());
  await button("Save settings").click();
  await expect(button("Weekly send")).toBeVisible();
  await page.reload();
  await button("Settings").click();
  await expect(page.getByLabel("Send day")).toHaveValue("3");
  await mode.selectOption("threshold");
  await page.getByLabel("CGPA trigger").selectOption("Medium");
  await page.getByLabel("Behaviour trigger").selectOption("Off");
  page.once("dialog", (d) => d.accept());
  await button("Save settings").click();
  await expect(button("Risk triggers")).toBeVisible();
  await mode.selectOption("review");
  await page.getByLabel(/Daily check/).fill("");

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
  await page.getByLabel("Search students").fill("Hamza");
  await button("View Hamza Ali CGPA").click();
  await expect(mail).toHaveValue(/See you soon/);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    390,
  );
});
