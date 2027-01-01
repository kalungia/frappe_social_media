import axios from 'axios';
window.axios = axios;

window.axios.defaults.headers.common['X-Requested-With'] = 'XMLHttpRequest';

axios.interceptors.response.use(response => response, async error => {
    if (error.hasOwnProperty('code') && error.code === 'ERR_CANCELED') {
        return Promise.reject(error)
    }

    const status = error.response.status;

    if (status === 419) {
        const refreshCsrfTokenUrl = route('social.refreshCsrfToken')

        const responseCsrfToken = await axios.get(refreshCsrfTokenUrl, {
            headers: {
                'Accept': 'text/html',
            },
        })

        const isLoginResponse = !responseCsrfToken.request.responseURL.startsWith(refreshCsrfTokenUrl);

        if (isLoginResponse) {
            window.location.reload();
        }

        if (!isLoginResponse) {
            return axios(error.response.config)
        }
    }

    if (status === 401) {
        window.location.reload();
    }

    return Promise.reject(error)
})
