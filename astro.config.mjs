import { defineConfig } from 'astro/config';
import { remarkReadingTime } from './src/utils/readingTime';
import { unified } from '@astrojs/markdown-remark';
import sitemap from '@astrojs/sitemap';
import mdx from '@astrojs/mdx';

// https://astro.build/config
export default defineConfig({
	site: 'https://blogs.peithonking.com',
	// base: '/',
	markdown: {
		// both colour sets are written into the HTML; PostContent.astro picks one by theme
		shikiConfig: {
			themes: { light: 'github-light', dark: 'github-dark' },
			defaultColor: false
		},
		processor: unified({
			remarkPlugins: [remarkReadingTime]
		})
	},
	integrations: [sitemap(), mdx()],
	output: 'static',
	prefetch: {
		prefetchAll: true,
		defaultStrategy: 'viewport'
	}
});
