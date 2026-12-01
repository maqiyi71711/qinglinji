const imageInput = document.querySelector("[data-image-input]");
const preview = document.querySelector("[data-image-preview]");
let objectUrl;

imageInput.addEventListener("change", () => {
    if (objectUrl) URL.revokeObjectURL(objectUrl);
    preview.hidden = true;
    preview.removeAttribute("src");
    objectUrl = undefined;

    const file = imageInput.files[0];
    if (!file) return;
    objectUrl = URL.createObjectURL(file);
    preview.src = objectUrl;
});

preview.addEventListener("load", () => {
    preview.hidden = false;
});
