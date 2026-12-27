import { expect, test, type Page } from "@playwright/test";

const newEmail = () => `user-${Date.now()}-${Math.floor(Math.random() * 1e6)}@example.com`;

async function register(page: Page) {
  await page.getByLabel("Email").fill(newEmail());
  await page.getByLabel("Password").fill("a good password");
  await page.getByRole("button", { name: "Create account" }).click();
}

async function writeCode(page: Page, code: string) {
  await page.locator(".monaco-editor .view-lines").click();
  await page.keyboard.press("ControlOrMeta+A");
  await page.keyboard.insertText(code);
}

test("a new user can register, solve a problem and see the verdict", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Create an account" }).first().click();
  await register(page);

  await page.getByRole("link", { name: "Reverse a String" }).click();
  await expect(page.getByRole("heading", { name: "Reverse a String" })).toHaveCount(1);
  // Trying the examples shows the output, and is not a submission.
  await writeCode(page, "print('hello')");
  await page.getByRole("button", { name: "Compile & Run" }).click();
  await expect(page.getByRole("status")).toContainText("0 / 1 examples passed");
  await expect(page.getByRole("group", { name: "Example results" })).toContainText("hello");
  await page.getByRole("button", { name: "Submit" }).click();
  await expect(page.getByRole("status")).toContainText("Wrong Answer");
  await expect(page.getByRole("status")).toContainText("0 / 3 tests passed");

  await writeCode(page, "print(input()[::-1])");
  await page.getByRole("button", { name: "Submit" }).click();
  await expect(page.getByRole("status")).toContainText("3 / 3 tests passed");

  await page.getByRole("button", { name: "Submissions" }).click(); // the tab beside the code
  await expect(page.locator("tbody tr")).toHaveCount(2);

  await page.getByRole("link", { name: "Problems" }).click();
  await expect(page.getByText("1 of")).toBeVisible();
  await expect(page.getByRole("listitem").filter({ hasText: "Reverse" })).toContainText("Solved");

  await page.getByRole("link", { name: "Submissions" }).click();
  await expect(page.locator("tbody tr")).toHaveCount(2);
  await expect(page.locator("tbody tr").first()).toContainText("Accepted");
});

test("logging in to submit keeps the code and returns to the problem", async ({ page }) => {
  await page.goto("/problems/sum");
  await writeCode(page, "print('my draft')");
  await page.getByRole("button", { name: "Log in to run or submit" }).click();
  await page.getByRole("button", { name: "Create an account" }).click();
  await register(page);
  await expect(page).toHaveURL(/\/problems\/sum$/);
  await expect(page.locator(".view-lines")).toContainText("my draft");
});

test("submissions need a login, and a wrong password is explained", async ({ page }) => {
  await page.goto("/submissions");
  await expect(page).toHaveURL(/\/login$/);
  await page.getByLabel("Email").fill("nobody@example.com");
  await page.getByLabel("Password").fill("wrong password");
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByRole("alert")).toHaveText("Wrong email or password");
});

test("the landing page works with animation turned off", async ({ browser }) => {
  const page = await browser.newPage({ reducedMotion: "reduce" });
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.locator(".scene canvas")).toBeVisible();
  await expect(page.getByRole("button", { name: "Pause animation" })).toHaveCount(0);
  expect(errors).toEqual([]);
  await page.close();
});

test("problems can be searched, and the theme is remembered", async ({ page }) => {
  await page.goto("/problems");
  await page.getByLabel("Search problems").fill("REV");
  await expect(page.getByRole("listitem")).toHaveText([/Reverse a String/]);
  await page.getByRole("button", { name: "hard" }).click();
  await expect(page.getByText("No problems match")).toBeVisible();

  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.getByRole("button", { name: "Use light theme" }).click();
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
});

test("C++ mistakes are explained, and solving earns points", async ({ page }) => {
  await page.goto("/login");
  await page.getByRole("button", { name: "Create an account" }).click();
  await register(page);
  await page.getByRole("link", { name: "Sum", exact: true }).click();
  await writeCode(page, "print('python draft')");
  await page.getByLabel("Language").selectOption("C++20");
  await expect(page.locator(".view-lines")).toContainText("int main()");

  const program = (end: string) =>
    `#include <iostream>\nint main() { long a, b; std::cin >> a >> b; std::cout << a + b${end} }`;
  await writeCode(page, program(""));
  await page.getByRole("button", { name: "Submit", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("Compilation Error");
  await expect(page.locator(".compile-error")).toContainText("main.cpp:2");
  await writeCode(page, program(";"));
  await page.getByRole("button", { name: "Submit", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("Accepted");

  await page.getByLabel("Language").selectOption("Python 3"); // each language keeps its draft
  await expect(page.locator(".view-lines")).toContainText("python draft");

  await page.getByRole("link", { name: "Profile" }).click();
  await expect(page.getByText("2 submissions")).toBeVisible();
  await expect(page.locator(".facts-grid")).toContainText("Points10");
  await page.locator(".calendar .day").last().hover();
  await expect(page.locator(".calendar-tip")).toContainText("2 submissions on");
  await page.getByRole("link", { name: "Accepted" }).click();
  await expect(page.getByRole("heading", { name: "Sum" })).toBeVisible();
  await expect(page.locator(".view-lines")).toContainText("std::cin");
  await page.getByRole("button", { name: "Open in editor" }).click();
  await expect(page.getByLabel("Language")).toHaveValue("cpp");
});

test("a problem can still be read when the editor cannot load", async ({ page }) => {
  await page.route(/\/assets\/Editor-.*\.js/, (route) => route.abort());
  await page.goto("/problems/sum");
  await expect(page.getByRole("alert")).toContainText("couldn't load");
  await expect(page.getByRole("heading", { name: "Sum" })).toBeVisible();

  await page.unroute(/\/assets\/Editor-.*\.js/);
  await page.getByRole("button", { name: "Reload the page" }).click();
  await expect(page.locator(".view-lines")).toBeVisible();
});

test("every problem opens", async ({ page }) => {
  await page.goto("/problems");
  const links = page.locator(".problem-rows a");
  await expect(links).toHaveCount(16);
  for (const title of await links.allTextContents()) {
    await page.getByRole("link", { name: title, exact: true }).click();
    await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
    await expect(page.locator(".view-lines")).toBeVisible();
    await page.getByRole("link", { name: "Problems" }).click();
  }
});
