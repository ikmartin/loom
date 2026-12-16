;;; export.el --- one Org note as the body of a page, for loom  -*- lexical-binding: t; -*-

;; loom runs this as `emacs -Q --batch -l export.el ROOT INPUT SRCDIR OUTPUT BOX', with HOME and the XDG folders in its own cache, so neither the person's configuration nor an org-id or org-roam database enters a render.
;; INPUT is the note as loom hands it over, its transclusions spliced in; SRCDIR is the note's own folder, where its links and #+INCLUDE resolve; the body HTML goes to OUTPUT.
;; No code the note carries runs: Babel is off, a macro that evaluates Lisp is refused, file-local variables and #+BIND are never read, and LaTeX is left to MathJax.
;; Nothing outside ROOT is read: an #+INCLUDE or #+SETUPFILE outside it, or of a URL, is skipped and said on stderr as "loom-refused: WHAT", and any other read outside it fails, save `load' reading one of Emacs's own libraries; each file read inside it is said as "loom-read: PATH", so loom can key its cache by them.
;; Cross-note matters are loom's: an id: link becomes an inert marker (__IDREF__), a citation another (__CITEREF__), a loom: link to a result a link loom resolves by its label, and loom resolves them from the quilt after export.
;; Each block's line in INPUT is written on it as data-line, so the page and its source can be scrolled to one place.
;; Words, formulas and what is marked up say where in INPUT they stand too, in characters, after BOX (data-run, data-at), for loom to check and to say where in the note that is.
;; A list item's checkbox becomes a marker too, BOX, its state and its line, which loom draws as a checkbox.
;; After the export.el of the site generator this is ported from: the theorem blocks, the anchors and the markers are its.

(setq enable-local-variables nil
      enable-local-eval nil
      backtrace-on-error-noninteractive nil)
(require 'subr-x)
(require 'org)
(require 'ox-html)
(require 'oc)
;; loom resolves ids from the quilt; org-id would read its own database of every file it has seen
(advice-add 'org-id-find :override #'ignore)

(setq org-export-use-babel nil
      org-export-allow-bind-keywords nil
      org-resource-download-policy nil
      org-html-link-org-files-as-html nil
      org-html-htmlize-output-type nil
      org-html-validation-link nil
      org-export-with-smart-quotes t)

(defconst loom-options
  '(:with-latex mathjax :with-toc nil :section-numbers nil :with-author nil :with-creator nil
    :with-broken-links mark :with-sub-superscript {} :cite-export "loom-marker")
  "What the note may not change by #+OPTIONS or its kin: above all `tex:', which would run LaTeX, and `#+cite_export:'.")
(advice-add 'org-export-get-environment :filter-return (lambda (plist) (org-combine-plists plist loom-options)))

;; --- nothing outside the quilt -----------------------------------------------

(defvar loom-root nil "The quilt's true name, ending in a slash.")
(defvar loom-guard nil "Non-nil while the note is exported: reads outside `loom-root' are refused.")
(defvar loom-lisp nil "The true names of the folders on `load-path' when the guard starts, each ending in a slash: under -Q, with no EMACSLOADPATH, Emacs's own lisp.")
(define-error 'loom-refused "loom refused to read outside the quilt" 'file-error)

(defun loom--inside-p (file)
  (string-prefix-p loom-root (file-truename (expand-file-name file))))

(defun loom--say (what file)
  (princ (format "loom-%s: %s\n" what (file-truename (expand-file-name file))) #'external-debugging-output))

(defun loom--library-p (file)
  "Whether FILE is what `load' is reading, a library under `loom-lisp'.

Emacs loads some of its own lisp on first use, as a Unicode table `capitalize' needs where the dump lacks it, through `insert-file-contents'; an #+INCLUDE or #+SETUPFILE of the same file is no load, so the guard still refuses it."
  (and load-true-file-name
       (string= (expand-file-name file) load-true-file-name)
       (let ((true (file-truename file)))
         (seq-some (lambda (dir) (string-prefix-p dir true)) loom-lisp))))

(defun loom--guard (orig file &rest args)
  (when (and loom-guard (not (loom--library-p file)))
    (unless (loom--inside-p file)
      (loom--say "refused" file)
      (signal 'loom-refused (list file)))
    (loom--say "read" file))
  (apply orig file args))
(advice-add 'insert-file-contents :around #'loom--guard)
(advice-add 'insert-file-contents-literally :around #'loom--guard)
(advice-add 'find-file-noselect :around #'loom--guard)

(defun loom--no-url (url &rest _)
  (princ (format "loom-refused: %s\n" url) #'external-debugging-output)
  (signal 'loom-refused (list url)))
(advice-add 'url-retrieve :override #'loom--no-url)
(advice-add 'url-retrieve-synchronously :override #'loom--no-url)

(defun loom--include (parameters)
  "An #+INCLUDE, at any depth, of a URL or a file outside the quilt includes nothing, and the export goes on."
  (let ((file (plist-get parameters :file)))
    (if (or (not loom-guard) (not file) (and (not (org-url-p file)) (loom--inside-p file)))
        parameters
      (princ (format "loom-refused: %s\n" file) #'external-debugging-output)
      (plist-put parameters :file nil))))
(advice-add 'org-export-parse-include-value :filter-return #'loom--include)

(defun loom--macros (templates)
  "Templates as `org-macro--set-templates' takes them, each that would evaluate Lisp replaced by a marker loom words."
  (list (mapcar (lambda (tm)
                  (if (and (stringp (cdr tm)) (string-match-p "\\`[ \t]*(eval\\>" (cdr tm)))
                      (cons (car tm) "@@html:<span class=\"loom-macro\"></span>@@")
                    tm))
                (car templates))))
(advice-add 'org-macro--set-templates :filter-args #'loom--macros)

;; --- theorem-like blocks -----------------------------------------------------

(defvar loom-envs
  '("theorem" "lemma" "proposition" "corollary" "conjecture" "definition" "math-example"
    "exercise" "problem" "remark" "construction" "slogan" "proof" "abstract" "claim" "example-math")
  "Blocks drawn as a result: #+begin_NAME, or \\begin{NAME} alone on its line. `example' stays Org's verbatim block.")

(defun loom--rewrite-envs (&rest _)
  "\\begin{NAME} and \\end{NAME} alone on a line, NAME in `loom-envs', as Org's own block, one line for one line."
  (let ((case-fold-search nil)
        (re (regexp-opt loom-envs t)))
    (goto-char (point-min))
    (while (re-search-forward (concat "^[ \t]*\\\\\\(begin\\|end\\){" re "}[ \t]*$") nil t)
      (replace-match (concat "#+" (match-string 1) "_" (match-string 2)) t t))))
(add-hook 'org-export-before-parsing-functions #'loom--rewrite-envs)

(defun loom--special-block (orig block contents info)
  (let ((name (downcase (or (org-element-property :type block) "")))
        (body (or contents "")))
    (cond
     ((string= name "proof")
      (format "<details class=\"env env-proof\" open>\n<summary class=\"env-label\">Proof</summary>\n%s</details>" body))
     ((string= name "details") (format "<details class=\"env env-details\">\n%s</details>" body))
     ((string= name "summary")
      (format "<summary class=\"env-label\">%s</summary>\n" (string-trim (replace-regexp-in-string "</?p>" "" body))))
     ((member name loom-envs)
      (format "<div class=\"env env-%s\">\n<p class=\"env-label\">%s</p>\n%s</div>"
              name (capitalize (car (last (split-string name "-")))) body))
     (t (funcall orig block contents info)))))
(advice-add 'org-html-special-block :around #'loom--special-block)

;; --- anchors a link can name -------------------------------------------------

(defvar loom--anchors nil "(slug . datum) for the note being exported.")
(defvar loom--refs 0)

(defun loom-slugify (s)
  "S lower-cased, each run of other than a letter or digit one hyphen; loom's `org.heading_slug' must agree."
  (let ((s (replace-regexp-in-string "[^a-z0-9]+" "-" (downcase (or s "")))))
    (replace-regexp-in-string "\\`-+\\|-+\\'" "" s)))

(defun loom--reference (_orig datum _info)
  "A heading's anchor is its slugged title, a second of one name taking -2; anything else TYPE-N in order, so a render is the same each time."
  (or (car (rassq datum loom--anchors))
      (let* ((base (if (eq (org-element-type datum) 'headline)
                       (let ((s (loom-slugify (org-element-property :raw-value datum)))) (if (string= s "") "section" s))
                     (format "%s-%d" (org-element-type datum) (setq loom--refs (1+ loom--refs)))))
             (slug base)
             (n 1))
        (while (assoc slug loom--anchors)
          (setq n (1+ n) slug (format "%s-%d" base n)))
        (push (cons slug datum) loom--anchors)
        slug)))
(advice-add 'org-export-get-reference :around #'loom--reference)

;; --- markers loom resolves ---------------------------------------------------

(defun loom--attr (s)
  (replace-regexp-in-string "\"" "&quot;" (org-html-encode-plain-text (or s ""))))

(org-link-set-parameters
 "id"
 :export (lambda (path desc _backend _info)
           (let ((id (downcase (string-trim path))))
             (format "<a class=\"idlink\" data-id=\"%s\" href=\"__IDREF__%s\">%s</a>" (loom--attr id) (loom--attr id) (or desc "__IDDESC__")))))

;; a link to a line of a file, [[file:run.py::12]], as Markdown writes one, run.py#L12
(advice-add 'org-publish-resolve-external-link :before-until
            (lambda (search &rest _) (and (string-match-p "\\`[0-9]+\\'" search) (concat "L" search))))

;; a link to a result by its label, as Markdown writes one; loom's `notes.links' resolves both
(org-link-set-parameters
 "loom"
 :export (lambda (path desc _backend _info)
           (format "<a href=\"loom:%s\">%s</a>" (loom--attr (string-trim path)) (or desc "__LOOMDESC__"))))

(defmacro loom--try (said or)
  "SAID, what says where words stand, or OR where working that out fails: it never costs the page."
  `(condition-case nil ,said (error ,or)))

(defun loom--cite (citation _style _backend _info)
  (loom--spanned
   (loom--try (loom--range (org-element-property :begin citation) (- (org-element-property :end citation) (or (org-element-property :post-blank citation) 0))) nil)
   (mapconcat
   (lambda (ref)
     (format "<span class=\"citeref\" data-key=\"%s\" data-suffix=\"%s\">__CITEREF__</span>"
             (loom--attr (org-element-property :key ref))
             (loom--attr (string-trim (replace-regexp-in-string
                                       "\\`[,;]" "" (string-trim (or (org-element-interpret-data (org-element-property :suffix ref)) "")))))))
   (org-cite-get-references citation) "")))
(org-cite-register-processor 'loom-marker :export-citation #'loom--cite :export-bibliography (lambda (&rest _) ""))

;; --- checkboxes --------------------------------------------------------------

(defvar loom-box nil "What begins a checkbox's marker, a word loom made that no note holds.")
(defvar loom--item-line nil "The line in INPUT of the item being written.")
(defvar loom--quiet nil "Non-nil where words are written into an attribute, as a bulleted item's term is, and cannot say where they stand.")

(defun loom--item (orig item contents info)
  "ITEM without the class Org gives it by its box, so a page checked and unchecked differs in its boxes alone."
  (let ((loom--item-line (get-text-property (org-element-property :begin item) 'loom-line))
        (loom--quiet (not (eq (org-element-property :type (org-export-get-parent item)) 'descriptive))))
    (replace-regexp-in-string "\\`\\(<\\(?:li\\|dt\\)\\) class=\"\\(?:on\\|off\\|trans\\)\"" "\\1" (funcall orig item contents info))))
(advice-add 'org-html-item :around #'loom--item)

(advice-add 'org-html-checkbox :override
            (lambda (box _info)
              (and box (format "%s%s%se" loom-box (pcase box ('on "x") ('off "o") (_ "h")) (or loom--item-line "")))))

;; --- each block's line -------------------------------------------------------

(defun loom--line (orig element &rest args)
  "ELEMENT's output with data-line, its line in INPUT, on its first tag; a display or raw HTML, which opens with none, wrapped in a div."
  (let ((out (apply orig element args))
        (line (get-text-property (or (org-element-property :post-affiliated element) (org-element-property :begin element) 1) 'loom-line)))
    (cond ((or (not line) (not (stringp out)) (string-empty-p out)) out)
          ((memq (org-element-type element) '(latex-environment export-block))
           (let ((range (and (eq (org-element-type element) 'latex-environment)
                             (loom--try (loom--range (org-element-property :post-affiliated element)
                                                     (save-excursion (goto-char (org-element-property :end element)) (skip-chars-backward " \t\n") (point)))
                                        nil))))
             (format "<div data-line=\"%d\"%s>%s</div>" line (if range (format " data-at=\"%s\"" range) "") out)))
          ((string-match "\\`\\([ \t\n]*<[a-z][a-z0-9]*\\)" out)
           (replace-match (format "\\1 data-line=\"%d\"" line) t nil out))
          (t out))))
(dolist (fn '(org-html-paragraph org-html-headline org-html-src-block org-html-example-block org-html-quote-block
              org-html-special-block org-html-plain-list org-html-item org-html-table org-html-latex-environment
              org-html-fixed-width org-html-verse-block org-html-center-block org-html-horizontal-rule
              org-html-export-block))
  (advice-add fn :around #'loom--line))

;; --- where words stand -------------------------------------------------------

(defvar loom--title nil "The note's title, as parsed, while it is written.")
(defvar loom--shift 0 "What to add to a position of `loom--title', parsed by itself, for its place in the buffer.")

(defconst loom-objects
  '(bold italic underline strike-through code verbatim link latex-fragment entity footnote-reference subscript superscript
    timestamp radio-target inline-src-block statistics-cookie citation)
  "The objects said to stand somewhere; not raw HTML, which may open what it does not close.")

(defun loom--range (a b)
  "Where A to B of the buffer stands in INPUT, as BOXs-e; BOX~ for words of an included file; nil where a macro wrote any of it."
  (let ((from (get-text-property a 'loom-at)) (to (get-text-property (1- b) 'loom-at)))
    (cond ((and from to (= (- to from) (- b a 1))) (format "%s%d-%d" loom-box from (1+ to)))
          ((not (get-text-property (save-excursion (goto-char a) (line-beginning-position)) 'loom-line)) (concat loom-box "~")))))

(defun loom--bounds (text)
  "Where the plain TEXT of a parsed note begins and ends in the buffer, by what stands before it, after it or around it, the indentation Org takes off a list item's lines put back; nil where that is not it."
  (let* ((parent (org-element-property :parent text))
         (held (memq text (org-element-contents parent)))
         (all (cond (held (org-element-contents parent))
                    ((memq text loom--title))
                    ((memq text (ensure-list (org-element-property :title parent))) (org-element-property :title parent))
                    ((memq text (ensure-list (org-element-property :tag parent))) (org-element-property :tag parent))))
         (all (if (memq text loom--title) loom--title all))
         (i (seq-position all text #'eq))
         (before (and i (> i 0) (nth (1- i) all)))
         (after (and i (nth (1+ i) all)))
         (at (cond ((null i) nil)
                   ((and (eq all loom--title) (null before)) 1)
                   ((stringp before) (let ((b (loom--bounds before))) (and b (- (cdr b) loom--shift))))
                   (before (org-element-property :end before))
                   (held (org-element-property :contents-begin parent))
                   ;; a citation in a title says nowhere that it begins
                   ((and after (not (stringp after)) (org-element-property :begin after)) (- (org-element-property :begin after) (length text)))
                   (t (save-excursion
                        (goto-char (org-element-property :begin parent))
                        (and (looking-at (if (eq (org-element-type parent) 'headline) org-complex-heading-regexp org-list-full-item-re))
                             (match-beginning 4))))))
         (at (and at (+ at loom--shift))))
    (and at (<= (point-min) at (point-max))
         (save-excursion
           (goto-char at)
           (and (let (case-fold-search) (looking-at (mapconcat #'regexp-quote (split-string text "\n") "\n[ \t]*")))
                (cons at (match-end 0)))))))

(defun loom--spanned (range html)
  (if range (format "<span data-at=\"%s\">%s</span>" range html) html))

(defun loom--run (range html)
  (if range (format "<span data-%s=\"%s\">%s</span>" (if (string-suffix-p "~" range) "at" "run") range html) html))

(defun loom--place (orig data info)
  "DATA's output, a run of words or an object, in a span saying where it stands."
  (let ((out (funcall orig data info)))
    (loom--try (loom--spot data out) out)))

(defun loom--spot (data out)
  (let ((type (org-element-type data)))
    (cond ((or loom--quiet (not (stringp out)) (string-blank-p out)) out)
          ((eq type 'plain-text)
           (let ((at (loom--bounds data)))
             (if at (loom--run (loom--range (car at) (cdr at)) out) out)))
          ((and (memq type loom-objects) (not (string-match-p "<img" out)))
           (let* ((begin (+ loom--shift (org-element-property :begin data)))
                  (end (- (+ loom--shift (org-element-property :end data)) (or (org-element-property :post-blank data) 0)))
                  (range (and (<= (point-min) begin) (< begin end) (<= end (point-max)) (loom--range begin end)))
                  (words (string-trim-right out)))
             (when (and range (memq type '(code verbatim)))
               (setq words (replace-regexp-in-string
                            "\\`\\(<code>\\)\\([^<]+\\)" (lambda (m) (concat "<code>" (loom--run (loom--range (1+ begin) (1- end)) (substring m 6)))) words t t)))
             (concat (loom--spanned range words) (substring out (length (string-trim-right out))))))
          (t out))))
(advice-add 'org-export-data :around #'loom--place)

(defun loom--code (orig block &rest args)
  "A block of code said to stand on the lines between its first and its last, or on all of them where each opens with a colon."
  (let ((out (apply orig block args)))
    (loom--try (loom--lines block out) out)))

(defun loom--lines (block out)
  (let* ((begin (org-element-property :post-affiliated block))
         (end (- (org-element-property :end block) (or (org-element-property :post-blank block) 0)))
         (plain (eq (org-element-type block) 'fixed-width))
         (a (save-excursion (goto-char begin) (line-beginning-position (if plain 1 2))))
         (b (save-excursion (goto-char end) (unless plain (forward-line (if (bolp) -1 0))) (point)))
         (range (and (stringp out) (< a b) (loom--range a b))))
    (if (and range (string-match "<pre[^>]*>\\([^<]+\\)</pre>" out))
        (replace-match (loom--run range (match-string 1 out)) t t out 1)
      out)))
(advice-add 'org-html-src-block :around #'loom--code)
(advice-add 'org-html-example-block :around #'loom--code)
(advice-add 'org-html-fixed-width :around #'loom--code)

(defun loom--title (orig contents info)
  "The body with the note's title above it as an h1, where it has one and #+OPTIONS does not turn it off: a page's only heading may be its title."
  (let* ((title (and (plist-get info :with-title) (plist-get info :title)))
         (at (save-excursion
               (goto-char (point-min))
               (and (re-search-forward "^[ \t]*#\\+title:[ \t]*" nil t) (point))))
         (line (and at (save-excursion (goto-char at) (get-text-property (line-beginning-position) 'loom-line))))
         (words (let ((loom--title title) (loom--shift (if at (1- at) 0))) (org-export-data title info))))
    (concat (if (org-string-nw-p words)
                (format "<h1 class=\"title\"%s>%s</h1>\n" (if line (format " data-line=\"%d\"" line) "") words)
              "")
            (funcall orig contents info))))
(advice-add 'org-html-inner-template :around #'loom--title)

;; --- the run -----------------------------------------------------------------

(let* ((args command-line-args-left)
       (root (file-name-as-directory (file-truename (nth 0 args))))
       (input (nth 1 args))
       (srcdir (file-name-as-directory (nth 2 args)))
       (output (nth 3 args)))
  (setq command-line-args-left nil)
  (with-temp-buffer
    (insert-file-contents input)
    (goto-char (point-min))
    (let ((n 1))
      (while (not (eobp))
        (put-text-property (line-beginning-position) (min (point-max) (1+ (line-end-position))) 'loom-line n)
        (setq n (1+ n))
        (forward-line 1)))
    (dotimes (i (buffer-size)) (put-text-property (1+ i) (+ 2 i) 'loom-at i))
    (setq default-directory srcdir
          loom-root root
          loom-box (nth 4 args)
          loom-lisp (mapcar (lambda (dir) (file-name-as-directory (file-truename dir))) (seq-filter #'stringp load-path))
          loom-guard t
          loom--anchors nil
          loom--refs 0)
    (let ((org-inhibit-startup t)) (org-mode))
    (let ((html (org-export-as 'html nil nil t)))
      (setq loom-guard nil)
      (with-temp-file output (insert html)))))
