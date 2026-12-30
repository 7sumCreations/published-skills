# Split a big skill into embedded steps

Read this when one long skill should become a parent with children.

## Is it worth it?
Good signs: over about 500 lines; steps that are used at different times; people ask for one step alone; a lesson often belongs to
one step only. Bad sign: every step needs all the others open at the same time.

## How
1. **List the steps, then show the owner the list before you build:** name, what goes in, what comes back. The names stay
   for years; a common start (`trial-setup`, `trial-run`) keeps them together in a list.
2. **The parent keeps:** the rules that hold in every step, the first questions, the plan, the table of steps, and the order
   that is easy to get wrong.
3. **Each child gets:** what it takes in, what it hands back, its text, and a line on how it works alone.
4. **Move the text by script, by line range,** not by rewriting. Afterwards list the lines of the old file that went
   nowhere. Only the parts meant for the parent may be on that list.
5. **Repair the pointers.** "See section 7" means nothing in another file. Write the skill's name and the heading.
6. **Leave a table "where the old sections went"** in the parent: other documents still name the old numbers.
7. **Scripts go with the step that runs them.** If two steps need the same script or reference, it belongs to a child of its
   own that both carry.
8. **New main version** for the parent: its structure changed.
9. Commit the children first, the parent last.

## Seen in practice
A skill of 869 lines became a parent of 236 lines and 11 steps. The check found three steps that pointed into another skill
without carrying it: they would have failed when used alone. So check every step alone, not only the parent.
