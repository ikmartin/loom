# Editing and deleting from Works

2026-12-22 · Library, following V059 and V069

## Finding the action

A person correcting a title guessed from a PDF had to hover over the row, open **digest…** and look under **Its entry**. Removal appeared there only for eligible works. For everyone else the absence of a command gave no clue whether they had missed it or the work had to stay.

I launched Zotero 10.0.11 with a separate temporary profile and data directory. Computer Use lacked permission to interact with its window, so I could not complete the task there or capture it. I traced a title change and a deletion in the installed code and checked the [editing instructions](https://www.zotero.org/support/adding_items_to_zotero#editing_items) and [collection and library actions](https://www.zotero.org/support/collections_and_tags#removing_items_from_a_collection).

In Zotero, selecting a row exposes editable fields in the item pane. In the installed app’s `chrome/content/zotero/elements/itemPaneHeader.js`, the title change reaches `setField` and `saveTx`. In `zoteroPane.js`, `deleteSelectedItems` checks whether the library is editable and distinguishes removing an item from a collection from sending it to Trash. Cancelling the prompt leaves the selection untouched by deletion. The trash operation in `xpcom/data/items.js` records the item in `deletedItems`, which makes recovery possible.

I also checked [JabRef’s entry editor](https://docs.jabref.org/finding-sorting-and-cleaning-entries/edit-entry). JabRef was not installed. Its guide describes opening the editor from the table with a double-click or Enter and returning with Escape. That round trip fits Works. A double-click would compete with the first click opening the paper, so Loom gives editing its own button.

## Trying it in Loom

Keep both actions beside the entry (V7). A click on the title still opens the paper. **Edit** and **Delete** stay visible without hovering or opening a tab. The list keeps its search and order (V5).

![Works with Edit and Delete beside each title](works.png)

Search for the key Gadgets24, choose **Edit**, and change “Gadget towers” to “Towers of gadgets”. The BibTeX follows the field. Loom keeps explicit Save, Cancel and Undo because several fields can change together with the citation key. The library correction leaves the author’s bibliography alone (P7).

![The changed title in the field and BibTeX](edit.png)

Choose **Delete**. Loom has no Trash, so the dialog identifies the title, key and any stored PDF or TeX source, warns that deletion is permanent and focuses Cancel. Cancel and Escape return focus to the same row. Confirming deletes the reference and only those library copies of its files that no other work shares. An original file outside the library stays where it was.

![Confirmation on the filtered list](delete.png)

V059 still limits deletion to works recorded as added by hand that nothing relies on. For a protected work, hovering, focusing or choosing **Delete** explains the first restriction the server found (V3). The server checks eligibility again on removal. Tests cover a new link or task arriving after the list was read, both refused without deleting the entry.

I repeated the edit, cancel and delete sequence in Chromium against a scratch copy of relloc’s library. The corrected work kept its id and PDF, cancelling kept the row, and confirming removed its reference file and left the other 66 works. I also checked the explanation on a protected row. The captures above use synthetic entries. The original quilt was untouched.
