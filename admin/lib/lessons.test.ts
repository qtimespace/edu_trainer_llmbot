import { describe, expect, it } from "vitest";
import { canApprove, groupByStudent, type Lesson, lessonSections, type TeacherTask } from "./lessons";

const t = (student_id: string, status: TeacherTask["status"], position = 1): TeacherTask => ({
  id: `${student_id}-${position}`, lesson_id: "l", student_id, agent_key: "devops", title: "x", statement: "",
  status, position, checks: [] });

describe("lessons", () => {
  it("groups drafts by student keeping order", () => {
    const g = groupByStudent([t("a", "draft", 1), t("b", "todo", 1), t("a", "draft", 2)]);
    expect([...g.keys()]).toEqual(["a", "b"]);
    expect(g.get("a")!.map((x) => x.position)).toEqual([1, 2]);
  });
  it("only drafts can be approved", () => {
    expect(canApprove("draft")).toBe(true);
    expect(canApprove("todo")).toBe(false);
    expect(canApprove("done")).toBe(false);
  });
});

describe("lesson sections by course", () => {
  const l = (id: string, position: number, course: string | null = null) =>
    ({ id, title: id, description: "", position, prep_status: "idle", prep_error: "", course }) as Lesson;
  const courses = [{ key: "math8", subject: "Математика", title: "М", lessons: 12 },
    { key: "phys8", subject: "Физика", title: "Ф", lessons: 30 }];

  it("puts course lessons under their subject and own lessons last", () => {
    const s = lessonSections([l("p1", 101, "phys8"), l("m1", 1, "math8"), l("own", 5), l("m2", 2, "math8")], courses);
    expect(s.map((x) => [x.key, x.lessons.map((y) => y.id)])).toEqual([
      ["math8", ["m1", "m2"]], ["phys8", ["p1"]], ["own", ["own"]]]);
    expect(s[1].subject).toBe("Физика");
  });

  it("shows an empty course section (to load its program) and no own section without own lessons", () => {
    const s = lessonSections([l("m1", 1, "math8")], courses);
    expect(s.map((x) => [x.key, x.lessons.length])).toEqual([["math8", 1], ["phys8", 0]]);
  });
});
