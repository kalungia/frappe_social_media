import Document from '@tiptap/extension-document'
import Div from '@/Extensions/TipTap/Div'
import Text from '@tiptap/extension-text'
import Link from '@tiptap/extension-link'
import emitter from "@/Services/emitter";

const useEditor = () => {
    const defaultExtensions = [
        Document,
        Div,
        Text,
        Link.configure({
            openOnClick: false,
            linkOnPaste: false,
        })
    ]

    const insertEmoji = ({editorId, emoji}) => {
        if (emoji.hasOwnProperty('native')) {
            emitter.emit('insertEmoji', {editorId, emoji});
        }
    }

    const insertContent = ({editorId, text}) => {
        emitter.emit('insertContent', {editorId, text});
    }

    const focusEditor = ({editorId}) => {
        emitter.emit('focusEditor', {editorId});
    }

    const isDocEmpty = (text) => {
        if (text === '<div></div>') {
            return true;
        }

        return text === '';
    }

    const getTextFromHtmlString = (htmlString) => {
        const tempElement = document.createElement("div");
        tempElement.innerHTML = htmlString;

        const innerHTML = tempElement.innerHTML;

        tempElement.remove();

        let result = innerHTML.replace(/<div><\/div>/g, '\n');

        result = result.replace(/<div>/g, '\n');

        result = result.replace(/<\/div>/g, '');

        result = result.replace(/<\/?[^>]+(>|$)/g, "");

        if (innerHTML.startsWith('<div>')) {
            result = result.substring(1);
        }

        return result;
    }

    return {
        defaultExtensions,
        insertEmoji,
        insertContent,
        focusEditor,
        isDocEmpty,
        getTextFromHtmlString,
    }
}

export default useEditor;
