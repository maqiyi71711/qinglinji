(() => {
const input = document.querySelector("[data-image-input]");
if (!input || input.dataset.previewStarted) return;
input.dataset.previewStarted = 'true';
const zone = document.querySelector("[data-image-dropzone]");
const preview = document.querySelector("[data-image-preview]");
const current = document.querySelector("[data-current-image]");
const remove = document.querySelector("[data-image-remove]");
const error = document.querySelector("[data-image-error]");
const clear = document.querySelector(".image-clear input");
let objectUrl;

function reset(message = "") {
    if (objectUrl) URL.revokeObjectURL(objectUrl);
    objectUrl = undefined;
    preview.hidden = true;
    preview.removeAttribute("src");
    remove.hidden = true;
    if (current) current.hidden = false;
    error.textContent = message;
    error.hidden = !message;
}

function show(file) {
    reset();
    if (!file) return;
    if (!/\.(jpe?g|png|webp)$/i.test(file.name)) {
        input.value = "";
        reset("请选择 JPG、JPEG、PNG 或 WebP 图片。");
        return;
    }
    if (file.size > Number(input.dataset.maxBytes)) {
        input.value = "";
        reset("图片大小不能超过 5 MB。");
        return;
    }
    if (clear) clear.checked = false;
    objectUrl = URL.createObjectURL(file);
    preview.src = objectUrl;
    remove.hidden = false;
}

input.addEventListener("change", () => show(input.files[0]));
preview.addEventListener("load", () => {
    if (!objectUrl || preview.src !== objectUrl) return;
    if (preview.naturalWidth * preview.naturalHeight > Number(input.dataset.maxPixels)) {
        input.value = "";
        reset("图片像素总数不能超过 2000 万。");
        return;
    }
    preview.hidden = false;
    if (current) current.hidden = true;
});
preview.addEventListener("error", () => {
    if (!objectUrl || preview.src !== objectUrl) return;
    input.value = "";
    reset("无法读取图片，请检查文件后重选。");
});
remove.addEventListener("click", () => {
    input.value = "";
    reset();
    input.focus();
});
clear?.addEventListener("change", () => {
    if (clear.checked && input.files.length) {
        input.value = "";
        reset();
    }
});
zone.addEventListener("dragover", (event) => {
    event.preventDefault();
    zone.classList.add("is-dragging");
});
zone.addEventListener("dragleave", () => zone.classList.remove("is-dragging"));
zone.addEventListener("drop", (event) => {
    event.preventDefault();
    zone.classList.remove("is-dragging");
    const { files } = event.dataTransfer;
    if (files.length !== 1) {
        if (files.length > 1) {
            input.value = "";
            reset("每件商品只能上传一张图片。");
        }
        return;
    }
    input.files = files;
    show(files[0]);
});
})();
